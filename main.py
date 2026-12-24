"""Entry point: scrape -> diff -> upload delta -> report. Runs once and exits."""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from kb import scrape
from kb.config import ConfigError, load_settings
from kb.zendesk import ZendeskSource


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scrape support docs to clean Markdown.")
    parser.add_argument("--scrape-only", action="store_true", help="write docs/ and exit, no API calls")
    parser.add_argument("--limit", type=int, default=None, help="process at most N articles")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    load_dotenv()
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    source = ZendeskSource(settings.zendesk_base, settings.zendesk_locale)
    result = scrape.collect(source, settings, limit=args.limit)
    thin = [i.article.id for i in result.items if i.thin]
    print(f"articles_seen: {result.total_seen} pages: {result.pages} "
          f"drafts_skipped: {result.drafts_skipped} selected: {len(result.items)}")

    if args.scrape_only:
        written = scrape.write_docs(result.items, settings.docs_dir)
        print(f"files_written: {len(written)} thin_bodies: {len(thin)} {thin[:5]}")
        return 0

    # Upload/diff lands in the next commit.
    print("nothing else to do yet (no upload step)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
