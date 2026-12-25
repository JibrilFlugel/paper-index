# paper-index

Support-docs scraper → clean Markdown → Gemini File Search store → daily delta job (the "OptiBot mini-clone" take-home).

`python main.py` reads every published article from support.optisigns.com (Zendesk Help Center API, no auth), writes `docs/<slug>-<article_id>.md`, embeds each file into a Gemini **File Search store** via API, tracks hashes in `state/index.json`, and writes `reports/last-run.json`. State: **399 articles → 399 files → 399 store documents, ~1,650 chunks (estimated)**.

## Setup and local run

```bash
cp .env.sample .env        # GEMINI_API_KEY from https://aistudio.google.com/apikey
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python main.py            # scrape + diff + upload delta + report, exit 0
.venv/bin/python main.py --dry-run  # scrape + diff only (no uploads, no writes)
.venv/bin/python main.py --limit 5  # first N articles (a limited run never removes)
docker build -t paper-index . && docker run --rm --env-file .env paper-index   # one pass, exits 0
```

`--simulate-update <article_id>` exercises the update path; `pytest -q` runs 120 tests.

## Daily job

`.github/workflows/daily.yml`: GitHub Actions (`cron: 0 2 * * *` = 09:00 +07, plus manual dispatch) runs pytest, builds the image, runs the container against the checkout (delta only), commits `docs/ state/ reports/`, and uploads the report artifact.

- Logs: https://github.com/JibrilFlugel/paper-index/actions/workflows/daily.yml
- Last run artefact: https://github.com/JibrilFlugel/paper-index/blob/main/reports/last-run.json

## Assistant

`kb/prompt.py` holds the brief's system prompt verbatim; the assistant is Gemini + File Search store + that instruction (`kb/chat.py`). UI: `.venv/bin/python scripts/serve_ui.py` serves http://127.0.0.1:8765 (`ui/index.html`, no build step; stdlib server in `kb/web.py`; the page only calls `/api/ask`, so the key never reaches the browser). **Live:** https://paper-index-jade.vercel.app. CLI: `.venv/bin/python scripts/ask.py "How do I add a YouTube video?"`. Retries once, then falls back to `GEMINI_FALLBACK_MODEL` on free-tier 503/504 spikes.

![Assistant answer](assets/assistant-screenshot.png)

## Chunking and delta

Chunking is server-side (`white_space_config`): **512 tokens/chunk, 64 overlap** — short H2/H3 articles, so one topic fits per chunk and overlap keeps cut lists readable. The report pairs the exact document count with a client-side chunk estimate (4 chars/token, same stride), labelled `chunk_count_method`.

`sha256` of the final Markdown is the truth: new id → write + upload; same hash → skip; changed → write, delete old document, upload new (Gemini documents are immutable); id gone → delete document + file (>10% removal aborts unless `--allow-mass-removal`). State saves per upload, so interrupted runs resume; orphan store docs (by `article_id` metadata) are deleted. Steady state: `added=0 updated=0 skipped=399 removed=0`; a store the key cannot see fails loudly (`--reset-state` re-ingests).

## Notes

- The brief's OpenAI Playground link is the Assistants API (shut down 26 Aug 2026); Gemini File Search is the Gemini equivalent on the free tier.
- Markdown: ATX headings, tables, fenced code, absolute image URLs, `#anchors`; each file starts with `Article URL / Article ID / Last updated / Section`.
- Real OptiBot is account-aware; this clone answers only from the docs (`EVALUATION.md`); free-tier Gemini may train on content; Actions cron is best-effort.
