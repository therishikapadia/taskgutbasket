# report.py: token + cost table for one or more chatbot versions.
#
# Every version writes results_<version>.json (a list of per-question records
# with input_tokens / output_tokens / run). This module turns those into one
# comparison table (printed + token_report.md) and answers_side_by_side.md.
# "Good answers" are scored against eval/expected.json.
#
# Usage (compare all versions found on disk):  python report.py
#         or a chosen set:                      python report.py baseline v2

import glob
import json
import os
import re
import sys
from collections import defaultdict

# USD per 1M tokens (Groq model page, checked 2026-12-15). Keep the model fixed
# across versions so the comparison measures prompt changes, not a price change.
PRICES = {
    "openai/gpt-oss-20b": {"input": 0.17, "cached_input": 0.09, "output": 0.36},
}
# Local runs have no per-token bill: price their tokens at gpt-oss-20b's Groq rates.
PRICES["qwen3:4b"] = PRICES["openai/gpt-oss-20b"]
PRICES["qwen3:4b-instruct-2507-q4_K_M"] = PRICES["openai/gpt-oss-20b"]

USD_TO_INR = 90.0  # approximate; edit to today's rate

EXPECTED_PATH = "eval/expected.json"


def cost_usd(rec):
    """input_tokens includes cached tokens; those are billed at the cached rate."""
    p = PRICES[rec["model"]]
    cached = rec.get("cached_input_tokens", 0)
    return (
        (rec["input_tokens"] - cached) * p["input"]
        + cached * p["cached_input"]
        + rec["output_tokens"] * p["output"]
    ) / 1_000_000


def _avg(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _norm(text):
    text = (text or "").lower()
    for a, b in (("\u2013", "-"), ("\u2014", "-"), ("\u2019", "'"),
                 ("\u00a0", " "), ("\u202f", " ")):
        text = text.replace(a, b)
    return text


def _has(text, phrase):
    """Case-insensitive phrase match; a number never matches inside a bigger number."""
    pattern = r"(?<!\d)" + re.escape(_norm(phrase)) + r"(?!\d)"
    return re.search(pattern, text) is not None


def load_expected():
    with open(EXPECTED_PATH, encoding="utf-8") as f:
        spec = json.load(f)
    return spec["decline_phrases"], {q["question"]: q for q in spec["questions"]}


def grade(rec, decline_phrases, expected):
    """Return (good, reason). reason says which check failed."""
    text = _norm(rec.get("answer"))
    if not text.strip():
        return False, "empty answer"
    if rec.get("finish_reason") == "length":
        return False, "cut off by output cap"

    exp = expected.get(rec["question"])
    if exp is None:
        return False, "question not in expected.json"

    for group in exp.get("must_include", []):
        if not any(_has(text, p) for p in group):
            return False, f"missing one of {group}"
    for p in exp.get("must_not_include", []):
        if _has(text, p):
            return False, f"contains '{p}'"
    if exp.get("decline") and not any(_has(text, p) for p in decline_phrases):
        return False, "did not decline / point to support"
    return True, "ok"


def summary_row(version, records, decline_phrases, expected):
    runs = sorted({r["run"] for r in records})
    good_per_run = [
        sum(grade(r, decline_phrases, expected)[0] for r in records if r["run"] == k)
        for k in runs
    ]
    good = _avg(good_per_run)
    good_txt = f"{good:.0f}" if len(runs) == 1 else f"{good:.1f}"
    n_questions = len(records) // len(runs)
    cost_per_1000_inr = _avg([cost_usd(r) for r in records]) * 1000 * USD_TO_INR
    return (
        f"| {version} "
        f"| {_avg([r['input_tokens'] for r in records]):,.0f} "
        f"| {_avg([r['output_tokens'] for r in records]):,.0f} "
        f"| {cost_per_1000_inr:,.2f} "
        f"| {_avg([r['latency_s'] for r in records]):.2f} "
        f"| {good_txt} / {n_questions} |"
    )


TABLE_HEADER = (
    "| Version | Avg input tokens | Avg output tokens "
    "| Est. cost per 1,000 questions (₹) | Avg latency (s) | Good answers (out of 15) |\n"
    "|---|---:|---:|---:|---:|---:|"
)


def load(version):
    with open(f"results_{version}.json", encoding="utf-8") as f:
        return json.load(f)


def build_report(versions):
    decline_phrases, expected = load_expected()
    rows = [summary_row(v, load(v), decline_phrases, expected) for v in versions]
    note = "\nCost is estimated by pricing the measured tokens at Groq's gpt-oss-20b rates.\n"
    return "\n".join([TABLE_HEADER] + rows) + "\n" + note


def write_side_by_side(versions, path="answers_side_by_side.md"):
    """Run-1 answer of each version per question, with pass/fail and the failed check."""
    decline_phrases, expected = load_expected()
    run1 = {v: {r["question"]: r for r in load(v) if r["run"] == 1} for v in versions}
    questions = list(dict.fromkeys(q for v in versions for q in run1[v]))

    lines = ["# Answers side by side (run 1)\n"]
    for i, q in enumerate(questions, 1):
        lines.append(f"## {i}. {q}\n")
        for v in versions:
            rec = run1[v].get(q)
            if rec is None:
                lines.append(f"**{v}**: (not run)\n")
                continue
            good, reason = grade(rec, decline_phrases, expected)
            mark = "PASS" if good else f"FAIL ({reason})"
            kb = f" · KB: {', '.join(rec['kb_ids'])}" if "kb_ids" in rec else ""
            lines.append(f"**{v}**: {mark}{kb}\n\n{(rec.get('answer') or '').strip()}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    versions = sys.argv[1:] or sorted(
        os.path.basename(p)[len("results_"):-len(".json")]
        for p in glob.glob("results_*.json")
    )
    report = build_report(versions)
    print(report)
    with open("token_report.md", "w", encoding="utf-8") as f:
        f.write(report)
    write_side_by_side(versions)
