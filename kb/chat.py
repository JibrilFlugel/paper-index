"""The grounded assistant call: prompt + File Search store -> answer with sources."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from google.genai import types

from .prompt import SYSTEM_PROMPT
from .store import is_retryable


@dataclass(frozen=True)
class ChatAnswer:
    text: str
    sources: list[tuple[str, str]] = field(default_factory=list)
    article_urls: list[str] = field(default_factory=list)
    model: str = ""

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "sources": [{"title": title, "uri": uri} for title, uri in self.sources],
            "article_urls": self.article_urls,
            "model": self.model,
        }


def build_config(store_name: str) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0.2,
        tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[store_name]))],
    )


def sources_from_response(response: Any) -> list[tuple[str, str]]:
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


def article_urls_from_text(text: str) -> list[str]:
    """The `Article URL:` lines the assistant is told to cite, in order of appearance."""
    urls: list[str] = []
    for line in (text or "").splitlines():
        if "Article URL:" not in line:
            continue
        tail = line.split("Article URL:", 1)[1].strip()
        url = tail.split()[0].strip("<>()[]").rstrip(".,") if tail else ""
        if url and url not in urls:
            urls.append(url)
    return urls


def ask(client: Any, model: str, store_name: str, question: str, *,
        attempts: int = 2, log: Callable[[str], None] | None = None) -> ChatAnswer:
    """One grounded answer; retries once on transient API errors (timeouts, 429, 5xx)."""
    response = None
    for attempt in range(max(1, attempts)):
        try:
            response = client.models.generate_content(
                model=model, contents=question, config=build_config(store_name))
            break
        except Exception as error:  # noqa: BLE001 - classified by is_retryable
            if attempt == attempts - 1 or not is_retryable(error):
                raise
            if log:
                log(f"retrying the assistant call after: {str(error)[:120]}")
            time.sleep(3.0)
    text = (getattr(response, "text", None) or "").strip()
    return ChatAnswer(
        text=text,
        sources=sources_from_response(response),
        article_urls=article_urls_from_text(text),
        model=model,
    )
