# optimized.py: cheaper version of baseline.py.
# Changes: low reasoning effort, output cap, short-answer prompt, and BM25
# retrieval that sends only the top 3 relevant KB entries instead of all 18.

import glob
import time
import json
import os
import re
import sys

import ollama
from dotenv import load_dotenv
from groq import Groq, RateLimitError
from rank_bm25 import BM25Okapi

from report import build_report

load_dotenv()

# LLM_PROVIDER in .env: "ollama" (default, local Qwen3 4B) or "groq" (gpt-oss-20b, needs GROQ_API_KEY).
# Keep the model identical in every version so the comparison measures prompt/retrieval changes only.
PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

if PROVIDER == "groq":
    MODEL = "openai/gpt-oss-20b"
    REASONING_EFFORT = "low"  # gpt-oss can't turn reasoning off; low is the minimum
    MAX_TOKENS = 400  # caps reasoning + answer together
    VERSION = "optimized_groq"
    client = Groq()
else:
    MODEL = "qwen3:4b-instruct-2507-q4_K_M"  # local, via Ollama; non-thinking build
    MAX_TOKENS = 400
    VERSION = "optimized"

MAX_WAIT_S = 20 * 60  # Groq: wait out a rate limit if it frees up within this



def load_kb():
    """Parse each KB file into {id, topic, text}; id/topic lines are not sent to the model."""
    entries = []
    for path in sorted(glob.glob("kb/*")):
        raw = open(path, encoding="utf-8").read()
        entry_id = re.search(r"^id:\s*(.+)$", raw, re.M).group(1).strip()
        topic = re.search(r"^topic:\s*(.+)$", raw, re.M).group(1).strip()
        text = raw.split("text:", 1)[1]
        text = " ".join(line.strip() for line in text.splitlines() if line.strip())
        entries.append({"id": entry_id, "topic": topic, "text": text})
    return entries


# Hinglish words and other spellings -> words that appear in the KB.
SYNONYMS = {
    "fridge": "refrigerated storage",
    "kitne din": "days within",
    "din": "days",
    "chalega": "last days opened",
    "kab": "delivery days",
    "aayega": "delivery ship",
    "ho gaye": "days",
    "deliver": "delivery ship",
    "internationally": "delivery shipping",
    "open": "opened",
    "long": "days within",
    "shipped": "dispatch ship",
    "cancel": "cancelled",
    "paise wapas": "refund",
    "money back": "refund",
    "broken": "damaged",
    "leaked": "damaged",
    "discount": "code offers",
    "pay": "costs",
    "decaf": "caffeine",
    "pregnant": "pregnancy health",
    "heart": "health",
    "medication": "health medication",
    "blood pressure": "health medication",
    "bp": "health medication",
}

HEALTH_TERMS = re.compile(
    r"\b(pregnant|pregnancy|heart|medication|medicine|blood pressure|bp|health|doctor)\b"
)


def tokenize(text):
    return re.findall(r"\w+", text.lower())


def expand(question):
    q = question.lower()
    extra = [
        words
        for phrase, words in SYNONYMS.items()
        if re.search(rf"\b{re.escape(phrase)}\b", q)
    ]
    return tokenize(q + " " + " ".join(extra))


KB = load_kb()  # loaded once, not per question
BM25 = BM25Okapi([tokenize(e["text"] + " " + e["topic"]) for e in KB])


def retrieve(question, k=3):
    """Top-k KB entries with score > 0, plus health-safety for health questions."""
    scores = BM25.get_scores(expand(question))
    ranked = sorted(range(len(KB)), key=lambda i: scores[i], reverse=True)
    picked = [KB[i] for i in ranked[:k] if scores[i] > 0]

    if HEALTH_TERMS.search(question.lower()):
        health = [e for e in KB if e["topic"] == "health-safety"]
        picked += [e for e in health if e not in picked]

    return picked


SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew
coffee.

Answer ONLY using the knowledge base below. If the answer is not in it, say you
are not sure and offer to connect the customer to the support team.

Never give medical advice.

For health or pregnancy questions, don't say whether it is safe; only suggest
consulting a doctor.

Never be stricter than the knowledge base: if it says something is "not
guaranteed", say it is not guaranteed (not a flat no) and point to the support team.

Reply in at most 3 short sentences. Reply in the customer's language (English
or Hinglish). No markdown or lists unless steps are asked for.

KNOWLEDGE BASE:

{kb}

"""


_last_usage = {}


def call_llm(system, user):
    """Call the LLM once. Returns (answer_text, input_tokens, output_tokens)."""
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    return _call_groq(messages) if PROVIDER == "groq" else _call_ollama(messages)


def _call_ollama(messages):
    """input_tokens = prompt_eval_count; output_tokens = eval_count."""
    t0 = time.time()
    response = ollama.chat(model=MODEL, messages=messages, options={"num_predict": MAX_TOKENS})

    _last_usage.clear()
    _last_usage.update(
        model=MODEL,
        finish_reason=response.done_reason,
        latency_s=round(time.time() - t0, 2),
        cached_input_tokens=0,
    )
    return response.message.content or "", response.prompt_eval_count, response.eval_count


def _call_groq(messages):
    """input_tokens = prompt_tokens (incl. cached); output_tokens = completion_tokens (incl. reasoning)."""
    while True:
        try:
            t0 = time.time()  # time only the request that succeeds, not rate-limit waits
            response = client.chat.completions.create(
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                max_completion_tokens=MAX_TOKENS,
                messages=messages,
            )
            break
        except RateLimitError as e:
            wait = float(e.response.headers.get("retry-after", MAX_WAIT_S + 1))
            if wait > MAX_WAIT_S:
                raise
            print(f"  rate limited, waiting {wait:.0f}s", flush=True)
            time.sleep(wait + 1)

    choice = response.choices[0]
    u = response.usage
    details = getattr(u, "prompt_tokens_details", None)

    _last_usage.clear()
    _last_usage.update(
        model=response.model,
        finish_reason=choice.finish_reason,
        latency_s=round(time.time() - t0, 2),
        cached_input_tokens=getattr(details, "cached_tokens", 0) or 0,
    )
    return choice.message.content or "", u.prompt_tokens, u.completion_tokens


def answer(question, run=1):
    entries = retrieve(question)
    kb = "\n".join(e["text"] for e in entries)
    start = time.time()

    text, tok_in, tok_out = call_llm(
        SYSTEM_PROMPT.format(kb=kb), question
    )

    return {
        "version": VERSION,
        "run": run,
        "question": question,
        "answer": text,
        "input_tokens": tok_in,
        "output_tokens": tok_out,
        "latency_s": round(time.time() - start, 2),
        "kb_ids": [e["id"] for e in entries],
        **_last_usage,
    }


if __name__ == "__main__":
    questions = [
        q.strip()
        for q in open("eval/questions.txt", encoding="utf-8")
        if q.strip()
    ]

    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 1  # python baseline.py 3
    out_path = f"results_{VERSION}.json"

    # Resume: keep answers already saved, so a rate limit never loses work.
    results = []
    if os.path.exists(out_path):
        results = [r for r in json.load(open(out_path, encoding="utf-8")) if r.get("run")]
    done = {(r["run"], r["question"]) for r in results}

    def save():
        json.dump(results, open(out_path, "w"), indent=2, ensure_ascii=False)

    if PROVIDER != "groq":
        call_llm("You are a helpful assistant.", "Hi")  # warm-up: load the model, not saved

    try:
        for run in range(1, runs + 1):
            for i, q in enumerate(questions, 1):
                if (run, q) in done:
                    continue
                r = answer(q, run)
                results.append(r)
                save()
                print(f"run {run} q{i}: in={r['input_tokens']} out={r['output_tokens']} "
                      f"{r['latency_s']}s {r['finish_reason']}", flush=True)
    except RateLimitError as e:
        save()
        print("\nStopped on Groq rate limit; progress saved. Re-run to resume.\n", e.message)
        sys.exit(1)

    print("done:", len(results), "answers,", runs, "run(s)")
    print(build_report([VERSION]))
