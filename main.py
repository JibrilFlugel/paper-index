"""Entry point: scrape -> diff -> upload delta -> report. Runs once and exits 0 on success."""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from kb import scrape
from kb.config import ConfigError, Settings, load_settings
from kb.pipeline import RunOptions, run
from kb.zendesk import ZendeskSource


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Support-docs scraper -> Gemini File Search store delta job.")
    parser.add_argument("--dry-run", action="store_true", help="scrape + diff only; no uploads, no writes")
    parser.add_argument("--limit", type=int, default=None, help="process at most N articles (never removes)")
    parser.add_argument("--scrape-only", action="store_true", help="write docs/*.md and exit")
    parser.add_argument("--simulate-update", metavar="ARTICLE_ID",
                        help="force one known article through the update path (proof of delta)")
    parser.add_argument("--allow-mass-removal", action="store_true", help="override the >10%% removal guard")
    parser.add_argument("--workers", type=int, default=1,
                        help="parallel uploads (default 1; useful for the first full ingest)")
    parser.add_argument("--reset-state", action="store_true",
                        help="discard state/index.json and re-ingest everything into this key's store")
    return parser.parse_args(argv)


def build_store(settings: Settings):
    from google import genai

    from kb.store import GeminiFileSearchStore

    client = genai.Client(api_key=settings.api_key)
    return GeminiFileSearchStore(client, settings)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    load_dotenv()
    try:
        settings = load_settings()
    except ConfigError as error:
        print(f"config error: {error}", file=sys.stderr)
        return 2

    source = ZendeskSource(settings.zendesk_base, settings.zendesk_locale)
    if args.scrape_only:
        result = scrape.collect(source, settings, limit=args.limit)
        written = scrape.write_docs(result.items, settings.docs_dir)
        print(f"articles_seen: {result.total_seen} pages: {result.pages} files_written: {len(written)}")
        return 0

    options = RunOptions(dry_run=args.dry_run, limit=args.limit,
                         simulate_update=args.simulate_update,
                         allow_mass_removal=args.allow_mass_removal,
                         workers=max(1, args.workers), reset_state=args.reset_state)
    try:
        store = None if args.dry_run else build_store(settings)
        report = run(settings, source, store, docs_dir=settings.docs_dir,
                     reports_dir=settings.reports_dir, options=options)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
