# Daily Brew: chatbot cost reduction + "Where is my order?" tool

Two things live in this repo:

1. **Brew Buddy chatbot cost comparison.** `baseline.py` (the naive version, which sends the whole knowledge base with every question) vs `optimized.py` (cheaper version). Both answer the same 15 eval questions, and `report.py` compares tokens, cost, latency and answer quality.
2. **"Where is my order?" (WISMO) tool** for the support team. A small web page to search orders, reply to open tickets and spot delayed shipments.

**Demo video:** https://drive.google.com/file/d/11o_9kUpzFYql696HFMJRnDADZfnKN7-G/view?usp=drive_link

The WISMO tool needs no model and runs in about a minute. The chatbot comparison needs a local model (a ~2.5 GB download).

---

## Quick start

Needs Python 3.10+ (tested on 3.15, macOS on an M1 with 8 GB of RAM).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### A. "Where is my order?" web page (~1 min)

```bash
.venv/bin/streamlit run app.py
```

Open http://localhost:8501. The data in `data/` is already generated. To rebuild it (the output is the same every time):

```bash
.venv/bin/python data/make_data.py
```

### B. Chatbot cost comparison (~5 min + model download)

1. Install [Ollama](https://ollama.com/download) (`brew install ollama` on macOS) and start it, either by opening the Ollama app or running `ollama serve` in a separate terminal.
2. Download the model (~2.5 GB, the slowest step):
   ```bash
   ollama pull qwen3:4b-instruct-2507-q4_K_M
   ```
3. Run both versions and the report:
   ```bash
   rm -f results_baseline.json results_optimized.json   # otherwise the scripts resume and skip saved answers
   .venv/bin/python baseline.py      # ~1 min
   .venv/bin/python optimized.py     # ~1 min
   .venv/bin/python report.py baseline optimized
   ```
   The table is printed and saved to `token_report.md`. Every answer, with PASS/FAIL, goes to `answers_side_by_side.md`.

Run several rounds to average out run-to-run variation, e.g. `.venv/bin/python optimized.py 3`.

### C. Or use Groq instead of a local model

Both scripts can call **gpt-oss-20b on Groq** instead of Ollama, so you don't need a model download, just an API key.

1. Get a key at https://console.groq.com/keys.
2. Create `.env` from the example and fill it in:
   ```bash
   cp .env.example .env
   # in .env:  GROQ_API_KEY=gsk_...   and   LLM_PROVIDER=groq
   ```
3. Run the same scripts. Results go to separate files (`results_baseline_groq.json`, `results_optimized_groq.json`), so they never mix with local runs:
   ```bash
   .venv/bin/python baseline.py
   .venv/bin/python optimized.py
   .venv/bin/python report.py baseline_groq optimized_groq
   ```
   The repo already has 2 baseline answers from the first Groq attempt in `results_baseline_groq.json`, and the script resumes from them. For a fresh run, delete it first: `rm -f results_baseline_groq.json results_optimized_groq.json`.

| Setting | Local (`ollama`, default) | Groq (`groq`) |
|---|---|---|
| Model | `qwen3:4b-instruct-2507-q4_K_M` | `openai/gpt-oss-20b` |
| Reasoning | none (instruct build) | baseline `medium`, optimized `low` (gpt-oss can't turn it off) |
| Output cap | baseline 4,096 / optimized 400 | baseline 4,096 / optimized 400 |
| Cost | none; tokens priced at Groq rates | real Groq bill; cached input tokens priced at the cheaper rate |

Groq's free tier allows 100 requests per day per organization (see below). A run uses 15 requests per version. When Groq says to wait up to 20 minutes, the script waits and retries; for a longer wait it saves progress and stops. Run it again to resume. With gpt-oss, the 400-token cap counts the model's reasoning too, so check `answers_side_by_side.md` for answers that were cut off.

---

## Results

Both versions run on the same local model, `qwen3:4b-instruct-2507-q4_K_M`, over the 15 questions in `eval/questions.txt`:

| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (₹) | Avg latency (s) | Good answers (out of 15) |
|---|---:|---:|---:|---:|---:|
| baseline | 1,009 | 52 | 17.11 | 3.17 | 15 / 15 |
| optimized | 280 | 37 | 5.49 | 2.60 | 15 / 15 |

**About 68% cheaper at the same answer quality.**

What `optimized.py` changes:
- **Retrieval:** instead of all 18 knowledge-base entries, it sends only the top 3 picked by BM25 (`rank_bm25`), with a small word list so Hinglish questions match ("kitne din" → days, "fridge" → refrigerated). For health questions the health-safety entry is always included.
- **Output cap:** at most 400 output tokens.
- **Prompt rules:**
  - reply in at most 3 short sentences, in the customer's language;
  - for health or pregnancy questions, don't say whether something is safe, only suggest a doctor;
  - never be stricter than the knowledge base ("not guaranteed" ≠ "no").

"Good answers" are scored automatically against `eval/expected.json`: each question lists facts the answer must contain and phrases it must not. The medical, IPL and Dubai questions must decline or point to support.

---

## Why a local model instead of Groq

The plan was to run both versions on **gpt-oss-20b via Groq's API**. That didn't work out in practice:

- Groq's free tier allows **100 requests per day for this model**, and the limit was already used up. Each new request had to wait about **14 minutes**, so a single 15-question run would have taken about 3 hours, and the full comparison about 6.
- A new API key didn't help: the limit is **per Groq organization**, not per key.

So the results above were produced locally on **Qwen3 4B** through Ollama (free, about 2–3 seconds per answer here). gpt-oss-20b itself needs ~13–16 GB of RAM and doesn't fit on an 8 GB laptop. Groq is still supported (section C) if you have a paid Groq tier or spare daily requests.

**Cost is still estimated at Groq's gpt-oss-20b prices.** A local model has no per-token bill, so `report.py` prices the measured tokens at Groq's rates, to show what the savings would be worth if hosted:

| | per 1M tokens |
|---|---:|
| Input | $0.17 |
| Cached input | $0.09 |
| Output | $0.36 |

Converted at `USD_TO_INR = 90.0` (approximate; edit it at the top of `report.py`). These are Groq's listed prices as checked on 2026-12-15; check https://groq.com/pricing for current ones.

**Use the instruct build of Qwen3 4B, not plain `qwen3:4b`.** `ollama pull qwen3:4b` currently downloads the *Thinking-2507* build, which always reasons and has no off switch. With thinking turned off, its reasoning leaked into the reply ("Okay, the user is asking…") and hit the output cap. Earlier runs are kept for reference in `results_baseline_qwen3_thinking.json`, `results_optimized_thinking_leak.json`, `results_optimized_v1.json` and `results_optimized_v2.json`.

---

## "Where is my order?" tool

Three tabs at http://localhost:8501:

- **Search:** phone number, order ID or AWB (spaces and capital letters don't matter). Shows all of that customer's orders, newest first. Delayed orders are red.
- **Open tickets:** each open ticket with the customer's latest order, flag badges and a suggested reply (a fixed template per status: packed / shipped / delivered / returned, or "please share your order ID" when the phone has no orders). Edit the reply and click **Send**: it's saved to `data/replies.csv` and the ticket is marked `closed` in `data/tickets.csv`. Nothing is actually sent to WhatsApp or email.
- **Flags:**
  - orders **shipped more than 7 days ago and still not delivered**;
  - customers with **more than 1 open ticket**.

Data (`data/make_data.py`, seeded):
- `orders.csv` has 1,000 orders and `tickets.csv` has 20 tickets. The original 4 sample orders and 2 sample tickets are kept unchanged.
- A `shipped_at` column was added to the orders for the delay flag.
- The generator treats 2026-12-15 as "today", while the page uses the real date, so more orders count as delayed over time.
- Pressing **Send** changes `tickets.csv`. Rerun `make_data.py` to reset it.

### Would search still be fast with 1 lakh orders?

**Today:** `wismo.search()` reads the CSV and scans every row, which is O(n) per search. That's fine for 1,000 orders, but at 1 lakh (100,000) orders every search reads all 100,000 rows.

**For 1 lakh orders: SQLite with B-tree indexes.**

| Index | Used for |
|---|---|
| `order_id` as the PRIMARY KEY | search by order ID |
| index on `awb` | search by AWB |
| composite index on `(customer_phone, created_at DESC)` | a customer's orders, newest first |

- Each lookup becomes O(log n) instead of O(n).
- The composite index stores a customer's orders already sorted by date, so "all orders for this phone, newest first" needs no extra sort.
- SQLite is a single file, built into Python, with no server to run.

```sql
CREATE TABLE orders (order_id TEXT PRIMARY KEY, customer_phone TEXT, created_at TEXT,
                     status TEXT, courier TEXT, awb TEXT, shipped_at TEXT, ...);
CREATE INDEX idx_orders_awb ON orders (awb);
CREATE INDEX idx_orders_phone_date ON orders (customer_phone, created_at DESC);
```

**In-memory alternative:** build hash maps once at startup:
- `phone → [orders sorted newest first]`
- `order_id → order`
- `awb → order`

Every search is then an O(1) lookup. This fits easily in memory for 1 lakh orders, but the maps have to be rebuilt whenever the data changes, and they aren't shared between processes, which SQLite handles for you.

---

## Files

| Path | What it is |
|---|---|
| `baseline.py` | Naive chatbot: full knowledge base in every prompt |
| `optimized.py` | Cheaper chatbot: retrieval + cap + prompt rules |
| `report.py` | Comparison table, `token_report.md`, `answers_side_by_side.md` |
| `kb/` | Knowledge base: 18 YAML entries |
| `eval/questions.txt` | The 15 test questions |
| `eval/expected.json` | What a good answer must and must not contain |
| `wismo.py` | WISMO logic: search, reply templates, flags, send |
| `app.py` | WISMO web page (Streamlit) |
| `data/make_data.py` | Generates `orders.csv` and `tickets.csv` |

## Troubleshooting

- **`ConnectionError` / "Failed to connect to Ollama":** Ollama isn't running. Open the Ollama app or run `ollama serve`.
- **`model "qwen3:4b-instruct-2507-q4_K_M" not found`:** run the `ollama pull` command from step B2.
- **The script says "done" instantly without running:** a `results_<version>.json` already exists and every question is saved. Delete it to rerun.
- **Port 8501 is busy:** `.venv/bin/streamlit run app.py --server.port 8502`.
- **Groq `RateLimitError` / "Stopped on Groq rate limit":** the free-tier daily limit was hit. Progress is saved; rerun later to resume, or switch to `LLM_PROVIDER=ollama`.
- **Groq `AuthenticationError`:** check `GROQ_API_KEY` in `.env`.
