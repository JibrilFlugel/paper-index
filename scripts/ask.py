"""Ask the grounded assistant a question from the command line.

Usage:
    python scripts/ask.py "How do I add a YouTube video?"
    python scripts/ask.py "..." --model gemini-helium --store fileSearchStores/...
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402
from google import genai  # noqa: E402

from kb import chat  # noqa: E402
from kb.config import load_settings  # noqa: E402
from kb.state import State  # noqa: E402
from kb.store import GeminiFileSearchStore  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask the OptiBot clone a question.")
    parser.add_argument("question")
    parser.add_argument("--model", default=None, help="override GEMINI_MODEL")
    parser.add_argument("--store", default=None, help="fileSearchStores/... name (default: from state/store list)")
    args = parser.parse_args(argv)

    load_dotenv()
    settings = load_settings()
    client = genai.Client(api_key=settings.api_key)

    store_name = args.store
    if not store_name:
        adapter = GeminiFileSearchStore(client, settings, log=lambda m: None)
        store_name = adapter.ensure_store(State.load(settings.state_path).store_name, require_existing=True)

    answer = chat.ask(client, args.model or settings.model, store_name, args.question,
                      fallback_model=settings.fallback_model, log=print)
    print(answer.text)

    print("\nSources:")
    if answer.sources:
        for title, uri in answer.sources:
            print(f"- {title}" + (f"  {uri}" if uri else ""))
    else:
        print("- none")

    print(f"\nArticle URL lines in answer: {len(answer.article_urls)}")
    for url in answer.article_urls:
        print(f"  Article URL: {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
