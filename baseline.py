# baseline.py: the naive version.
# Sends the WHOLE knowledge base every time.

import glob
import time
import json
import os
import sys

from dotenv import load_dotenv
from groq import Groq, RateLimitError

from report import build_report

load_dotenv()  # reads GROQ_API_KEY from .env

# Keep MODEL and REASONING_EFFORT identical in every version so the
# comparison measures prompt/retrieval changes only.
MODEL = "openai/gpt-oss-20b"
REASONING_EFFORT = "medium"
VERSION = "baseline"

client = Groq()

MAX_WAIT_S = 20 * 60  # wait out a rate limit if Groq says it frees up within this


def load_kb():
    text = ""

    for path in sorted(glob.glob("kb/*")):
        text += open(path, encoding="utf-8").read() + "\n"

    return text


SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew
coffee.

Answer ONLY using the knowledge base below. If the answer is not in it, say you
are not sure and offer to connect the customer to the support team.

Never give medical advice.

KNOWLEDGE BASE:

{kb}

"""


_last_usage = {}


def call_llm(system, user):
    """Call gpt-oss-20b on Groq once. Returns (answer_text, input_tokens, output_tokens).

    Token numbers come from response.usage (what Groq bills).
    input_tokens = prompt_tokens (includes any tokens served from Groq's cache).
    output_tokens = completion_tokens (includes the model's reasoning tokens).
    Cached / reasoning counts are kept in _last_usage for the cost report.
    """
    while True:
        try:
            t0 = time.time()  # time only the request that succeeds, not rate-limit waits
            response = client.chat.completions.create(
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                max_completion_tokens=4096,  # Groq default is 1024, too tight with reasoning
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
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
    prompt_details = getattr(u, "prompt_tokens_details", None)
    completion_details = getattr(u, "completion_tokens_details", None)

    _last_usage.clear()
    _last_usage.update(
        model=response.model,
        finish_reason=choice.finish_reason,
        latency_s=round(time.time() - t0, 2),
        cached_input_tokens=getattr(prompt_details, "cached_tokens", 0) or 0,
        reasoning_tokens=getattr(completion_details, "reasoning_tokens", 0) or 0,
    )
    return choice.message.content or "", u.prompt_tokens, u.completion_tokens


def answer(question, run=1):
    kb = load_kb()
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

    try:
        for run in range(1, runs + 1):
            for i, q in enumerate(questions, 1):
                if (run, q) in done:
                    continue
                r = answer(q, run)
                results.append(r)
                save()
                print(f"run {run} q{i}: in={r['input_tokens']} "
                      f"(cached {r['cached_input_tokens']}) out={r['output_tokens']}",
                      flush=True)
    except RateLimitError as e:
        save()
        print("\nStopped on Groq rate limit; progress saved. Re-run to resume.\n",
              e.message)
        sys.exit(1)

    print("done:", len(results), "answers,", runs, "run(s)")
    print(build_report([VERSION]))
