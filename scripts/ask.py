"""Ask the grounded assistant a question and print the answer with its sources.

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
from google.genai import types  # noqa: E402

from kb.config import load_settings  # noqa: E402
from kb.prompt import SYSTEM_PROMPT  # noqa: E402
from kb.state import State  # noqa: E402
from kb.store import GeminiFileSearchStore  # noqa: E402


def build_config(store_name: str) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0.2,
        tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[store_name]))],
    )


def ask(client: genai.Client, model: str, store_name: str, question: str):
    return client.models.generate_content(model=model, contents=question,
                                          config=build_config(store_name))


def sources_from_response(response) -> list[tuple[str, str]]:
    """Unique (title, uri) pairs from grounding chunks, in citation order."""
    found: list[tuple[str, str]] = []
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return found
    metadata = getattr(candidates[0], "grounding_metadata", None)
    for chunk in getattr(metadata, "grounding_chunks", None) or []:
        context = getattr(chunk, "retrieved_context", None)
        if context is None:
            continue
        pair = (getattr(context, "title", "") or "", getattr(context, "uri", "") or "")
        if pair not in found and any(pair):
            found.append(pair)
    return found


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
        store_name = adapter.ensure_store(State.load(settings.state_path).store_name)

    response = ask(client, args.model or settings.model, store_name, args.question)
    text = (getattr(response, "text", None) or "").strip()
    print(text)

    sources = sources_from_response(response)
    print("\nSources:")
    if sources:
        for title, uri in sources:
            print(f"- {title}" + (f"  {uri}" if uri else ""))
    else:
        print("- none")

    cited = [line.strip() for line in text.splitlines() if "Article URL:" in line]
    print(f"\nArticle URL lines in answer: {len(cited)}")
    for line in cited:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
