# paper-index

Support-docs scraper → clean Markdown → Gemini File Search store → daily delta job (the "OptiBot mini-clone" take-home).

`python main.py` reads every published article from support.optisigns.com (Zendesk Help Center API, no auth), converts each to clean Markdown in `docs/<slug>-<article_id>.md`, embeds every document into a Gemini **File Search store** through the API (no UI upload), records what the store holds in `state/index.json`, and writes `reports/last-run.json`. Current state: **399 articles (4 pages) → 399 files → 399 store documents, ~1,650 chunks (estimated)**.

## Setup and local run

```bash
cp .env.sample .env        # GEMINI_API_KEY from https://aistudio.google.com/apikey
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python main.py            # scrape + diff + upload delta + report, exit 0
.venv/bin/python main.py --dry-run  # scrape + diff only: no uploads, no writes
.venv/bin/python main.py --limit 5  # first N articles (a limited run never removes)
.venv/bin/python main.py --simulate-update <article_id>   # force one article through the update path
.venv/bin/python main.py --reset-state                    # discard state and re-ingest into this key's store
docker build -t paper-index . && docker run --rm --env-file .env paper-index          # one pass, exits 0
```

Add `-v "$PWD:/app" --user "$(id -u):$(id -g)"` to the `docker run` to keep `docs/`, `state/`, `reports/` on the host.

## Daily job

`.github/workflows/daily.yml` runs on GitHub Actions (`cron: 0 2 * * *` = 09:00 +07, plus manual dispatch): tests, build image, run the container against the checkout so only the delta uploads, commit `docs/ state/ reports/` back, upload the report artefact.

- Logs: https://github.com/JibrilFlugel/paper-index/actions/workflows/daily.yml
- Last run artefact: https://github.com/JibrilFlugel/paper-index/blob/main/reports/last-run.json

## Assistant

`kb/prompt.py` holds the brief's system prompt verbatim; the assistant is Gemini + the File Search store as a tool + that system instruction: `.venv/bin/python scripts/ask.py "How do I add a YouTube video?"` prints the answer, the grounding sources, and the count of `Article URL:` lines. Transcript: `assets/ask-youtube.txt`.

![Assistant answer](assets/assistant-screenshot.png)

## Chunking and delta

Chunking is server-side (`white_space_config`): **512 tokens/chunk, 64 overlap** — articles are short H2/H3 sections (median ~8 kB HTML), so 512 tokens keeps roughly one topic per chunk instead of merging sibling sections; 64 overlap keeps a cut list readable. The API exposes no chunk count, so the report gives the exact document count plus a client-side estimate (4 chars/token, same stride), labelled in `chunk_count_method`.

`sha256` of the final Markdown is the truth (`updated_at` kept for reference): new id → write + upload; same hash → skipped; different hash → write, delete old document, upload new (Gemini documents are immutable); id gone from a complete listing → delete document + file. Removing >10% of known ids in one run aborts unless `--allow-mass-removal`. State is saved after every upload, so an interrupted run resumes; each run also deletes orphan store documents (matched by `article_id` metadata) left by an interrupted state save, so the store keeps exactly one document per article. Steady state: `added=0 updated=0 skipped=399 removed=0`. If state names a store this API key cannot see (a key from another Google project), the job fails loudly instead of creating an empty store; `--reset-state` re-ingests into the key's project.

## Notes

- **The brief's OpenAI path is stale**: the linked OpenAI Playground is the Assistants API, shut down 26 Aug 2026; Gemini's File Search store via `google-genai` is the "Gemini equivalent" and runs on the free tier.
- **Markdown rules**: ATX headings (body H1 demoted), GFM pipe tables, fenced code with language, absolute image URLs (`//…` → `https://`), YouTube iframes → watch links, `#anchors` kept, empty/`javascript:` anchors removed, `span`/`font`/`style`/`script` dropped. The API returns article bodies only (no nav/ads); every file starts with `Article URL:` / `Article ID:` / `Last updated:` / `Section:`.
- **Real OptiBot vs clone**: the live bot is account-aware and cites one doc link; this clone answers only from the uploaded docs per the brief's prompt, with up to 3 `Article URL:` lines.
- Gemini free tier may use content to improve Google products (public docs corpus). Actions cron is best-effort and pauses scheduled workflows after 60 days of repo inactivity.
