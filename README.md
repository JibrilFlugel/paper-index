# paper-index

Support-docs scraper → clean Markdown → Gemini File Search store → daily delta job (the "OptiBot mini-clone" take-home).

`python main.py` reads every published article from support.optisigns.com (Zendesk Help Center API, no auth), converts each to Markdown in `docs/<slug>-<article_id>.md`, embeds every document into a Gemini **File Search store** through the API (no UI upload), records what the store holds in `state/index.json`, and writes `reports/last-run.json`. State: **399 articles (4 pages) → 399 files → 399 store documents, ~1,650 chunks (estimated)**.

## Setup and local run

```bash
cp .env.sample .env        # GEMINI_API_KEY from https://aistudio.google.com/apikey
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python main.py            # scrape + diff + upload delta + report, exit 0
.venv/bin/python main.py --dry-run  # scrape + diff only: no uploads, no writes
.venv/bin/python main.py --limit 5  # first N articles (a limited run never removes)
.venv/bin/python main.py --simulate-update <article_id>   # force one article through the update path
docker build -t paper-index . && docker run --rm --env-file .env paper-index          # one pass, exits 0
```

## Daily job

`.github/workflows/daily.yml` runs on GitHub Actions (`cron: 0 2 * * *` = 09:00 +07, plus manual dispatch): tests, build image, run the container against the checkout (delta only), commit `docs/ state/ reports/` back, upload the report artefact.

- Logs: https://github.com/JibrilFlugel/paper-index/actions/workflows/daily.yml
- Last run artefact: https://github.com/JibrilFlugel/paper-index/blob/main/reports/last-run.json

## Assistant and chat UI

`kb/prompt.py` holds the brief's system prompt verbatim; the assistant is Gemini + the File Search store as a tool + that instruction (`kb/chat.py`). Chat UI: `.venv/bin/python scripts/serve_ui.py` serves http://127.0.0.1:8765 (`ui/index.html`, no build step; stdlib server in `kb/web.py`; the page only calls `/api/ask`, so the key never reaches the browser). **Live:** https://paper-index-jade.vercel.app (Vercel static `ui/` + Python function `api/ask.py`, `vercel.json`; env `GEMINI_API_KEY`, `FILE_SEARCH_STORE`; `vercel --prod` redeploys; the call retries once, then falls back to `GEMINI_FALLBACK_MODEL` on free-tier 503/504 spikes). CLI: `.venv/bin/python scripts/ask.py "How do I add a YouTube video?"` prints the answer, grounding sources and `Article URL:` lines.

![Assistant answer](assets/assistant-screenshot.png)

## Chunking and delta

Chunking is server-side (`white_space_config`): **512 tokens/chunk, 64 overlap** — articles are short H2/H3 sections, so 512 keeps roughly one topic per chunk and 64 overlap keeps cut lists readable. The report pairs the exact document count with a client-side chunk estimate (4 chars/token, same stride), labelled `chunk_count_method`.

`sha256` of the final Markdown is the truth (`updated_at` kept for reference): new id → write + upload; same hash → skipped; different hash → write, delete old document, upload new (Gemini documents are immutable); id gone from a complete listing → delete document + file. Removing >10% of known ids in one run aborts unless `--allow-mass-removal`. State is saved after every upload, so an interrupted run resumes; each run also deletes orphan store documents (matched by `article_id` metadata) left by an interrupted state save. Steady state: `added=0 updated=0 skipped=399 removed=0`. A store the key cannot see (another Google project) fails loudly instead of silently creating an empty one; `--reset-state` re-ingests into the key's project.

## Notes

- **Brief's OpenAI path is stale**: its Playground link is the Assistants API (shut down 26 Aug 2026); Gemini's File Search store is the "Gemini equivalent" on the free tier.
- **Markdown rules**: ATX headings, GFM pipe tables, fenced code with language, absolute image URLs (`//…` → `https://`), YouTube iframes → watch links, `#anchors` kept, empty/`javascript:` anchors removed, `span`/`font`/`style`/`script` dropped; every file starts with `Article URL:` / `Article ID:` / `Last updated:` / `Section:` (the API body has no nav/ads).
- **Real OptiBot vs clone**: the live bot is account-aware; this clone answers only from the uploaded docs, citing up to 3 `Article URL:` lines.
- Free-tier Gemini may use content to improve Google products (public corpus); Actions cron is best-effort and pauses after 60 days of repo inactivity.
