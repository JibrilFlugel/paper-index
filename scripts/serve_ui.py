"""Run the OptiBot clone chat UI locally.

    python scripts/serve_ui.py [--port 8765]

The API key stays on the server; the page only calls /api/ask on localhost.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402
from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

from kb import chat  # noqa: E402
from kb.config import load_settings  # noqa: E402
from kb.state import State  # noqa: E402
from kb.store import GeminiFileSearchStore  # noqa: E402
from kb.web import ChatApp, serve  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the OptiBot clone chat UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--model", default=None, help="override GEMINI_MODEL")
    args = parser.parse_args(argv)

    load_dotenv()
    settings = load_settings()
    client = genai.Client(api_key=settings.api_key,
                          http_options=types.HttpOptions(timeout=90_000))  # bound one attempt
    adapter = GeminiFileSearchStore(client, settings, log=lambda m: None)
    store_name = adapter.ensure_store(State.load(settings.state_path).store_name, require_existing=True)
    model = args.model or settings.model

    def ask_fn(question: str) -> chat.ChatAnswer:
        return chat.ask(client, model, store_name, question,
                        fallback_model=settings.fallback_model, log=print)

    app = ChatApp(ask_fn)
    app.log(f"assistant: model={model} store={store_name}")
    serve(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
