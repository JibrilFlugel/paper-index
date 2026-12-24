"""Gemini File Search store adapter. Every network call to the vector store lives here."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from .config import Settings

_RETRYABLE = ("429", "resource_exhausted", "rate limit", "503", "unavailable", "500", "deadline",
              "timeout", "timed out", "connection reset", "remotely disconnected")


@dataclass(frozen=True)
class StoreDoc:
    name: str
    display_name: str
    metadata: dict[str, str] = field(default_factory=dict)


class StoreNotVisibleError(RuntimeError):
    """The API key cannot see the store the state points at (different Google project?)."""


class Store(Protocol):
    """What the pipeline needs from a vector store (faked in tests)."""

    def ensure_store(self, preferred: str = "", require_existing: bool = False) -> str: ...
    def upload(self, md_path: Path, article_id: str, url: str, sha256: str) -> str: ...
    def delete(self, doc_name: str) -> None: ...
    def list_documents(self) -> list[StoreDoc]: ...


def is_retryable(error: Exception) -> bool:
    text = str(error).lower()
    return any(marker in text for marker in _RETRYABLE)


def with_retry(fn: Callable[[], Any], *, attempts: int = 6, base: float = 4.0,
               log: Callable[[str], None] = print) -> Any:
    """Exponential backoff on rate limits / transient API errors."""
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as error:  # noqa: BLE001 - classified by is_retryable
            if attempt == attempts - 1 or not is_retryable(error):
                raise
            delay = min(base * (2 ** attempt), 120.0)
            log(f"retry {attempt + 1}/{attempts - 1} in {delay:.0f}s: {str(error)[:160]}")
            time.sleep(delay)
    raise RuntimeError("unreachable")


def _str_value(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key, item.get(key.replace("_", "")))
    return getattr(item, key, None)


def document_name_from_operation(operation: Any) -> str:
    """Best-effort extraction of the created document name from the LRO response."""
    response = getattr(operation, "response", None)
    if response is None and isinstance(operation, dict):
        response = operation.get("response")
    candidates: list[Any] = [response]
    if response is not None:
        nested = _str_value(response, "document")
        if nested is not None:
            candidates.append(nested)
    for candidate in candidates:
        if candidate is None:
            continue
        name = _str_value(candidate, "name")
        if isinstance(name, str) and "/documents/" in name:
            return name
    return ""


class GeminiFileSearchStore:
    """Thin wrapper over google-genai file_search_stores + operations."""

    def __init__(self, client: Any, settings: Settings,
                 log: Callable[[str], None] = print, poll_seconds: float = 2.0):
        self.client = client
        self.settings = settings
        self.log = log
        self.poll_seconds = poll_seconds
        self.store_name = ""

    # ---- store lifecycle -------------------------------------------------
    def ensure_store(self, preferred: str = "", require_existing: bool = False) -> str:
        stores = list(self.client.file_search_stores.list())
        for store in stores:
            if preferred and store.name == preferred:
                self.store_name = store.name
                return self.store_name
        for store in stores:
            if getattr(store, "display_name", "") == self.settings.store_display_name:
                self.store_name = store.name
                return self.store_name
        if preferred and require_existing:
            raise StoreNotVisibleError(
                f"state expects file search store {preferred} but this API key cannot see it "
                f"({len(stores)} store(s) visible to the key); use the key that owns the store, "
                f"or re-ingest into this key's project with --reset-state"
            )
        created = self.client.file_search_stores.create(config={
            "display_name": self.settings.store_display_name,
            "embedding_model": self.settings.embedding_model,
        })
        self.store_name = created.name
        self.log(f"created file search store: {self.store_name}")
        return self.store_name

    def list_documents(self) -> list[StoreDoc]:
        docs: list[StoreDoc] = []
        for doc in self.client.file_search_stores.documents.list(parent=self.store_name):
            metadata: dict[str, str] = {}
            for item in getattr(doc, "custom_metadata", None) or []:
                key = _str_value(item, "key")
                value = _str_value(item, "string_value")
                if value is None:
                    value = _str_value(item, "numeric_value")
                if key:
                    metadata[str(key)] = "" if value is None else str(value)
            docs.append(StoreDoc(name=doc.name, display_name=getattr(doc, "display_name", "") or "",
                                 metadata=metadata))
        return docs

    # ---- write path ------------------------------------------------------
    def upload(self, md_path: Path, article_id: str, url: str, sha256: str) -> str:
        config = {
            "display_name": url,
            "chunking_config": {
                "white_space_config": {
                    "max_tokens_per_chunk": self.settings.chunk_tokens,
                    "max_overlap_tokens": self.settings.chunk_overlap,
                }
            },
            "custom_metadata": [
                {"key": "article_id", "string_value": article_id},
                {"key": "sha256", "string_value": sha256},
                {"key": "article_url", "string_value": url},
            ],
        }

        def start() -> Any:
            return self.client.file_search_stores.upload_to_file_search_store(
                file=str(md_path), file_search_store_name=self.store_name, config=config)

        operation = with_retry(start, log=self.log)
        while not getattr(operation, "done", False):
            time.sleep(self.poll_seconds)
            operation = self.client.operations.get(operation)
        operation_error = getattr(operation, "error", None)
        if operation_error:
            raise RuntimeError(f"upload operation failed for {article_id}: {operation_error}")

        doc_name = document_name_from_operation(operation)
        if not doc_name:
            doc_name = self._find_document_by_display(url)
        if not doc_name:
            raise RuntimeError(f"could not resolve document name for {article_id}")
        return doc_name

    def _find_document_by_display(self, display_name: str) -> str:
        for doc in self.list_documents():
            if doc.display_name == display_name:
                return doc.name
        return ""

    def delete(self, doc_name: str) -> None:
        if not doc_name:
            return

        def remove() -> Any:
            return self.client.file_search_stores.documents.delete(name=doc_name, config={"force": True})

        try:
            with_retry(remove, log=self.log)
        except Exception as error:  # noqa: BLE001 - deleting a missing doc is success
            text = str(error).lower()
            if "404" in text or "not found" in text:
                return
            raise
