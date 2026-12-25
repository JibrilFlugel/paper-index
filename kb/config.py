"""Environment-driven settings. No secrets are ever read at import time."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    api_key: str
    store_display_name: str
    embedding_model: str
    model: str
    chunk_tokens: int
    chunk_overlap: int
    zendesk_base: str
    zendesk_locale: str
    docs_dir: Path
    state_path: Path
    reports_dir: Path
    fallback_model: str = "gemini-3.5-flash-lite"


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build Settings from the environment. `env` is injectable for tests."""
    e = os.environ if env is None else env
    api_key = (e.get("GEMINI_API_KEY") or e.get("GOOGLE_API_KEY") or e.get("API_KEY") or "").strip()
    if not api_key:
        raise ConfigError("GEMINI_API_KEY is not set (or API_KEY / GOOGLE_API_KEY; copy .env.sample to .env)")

    chunk_tokens = int(e.get("CHUNK_TOKENS", "512"))
    chunk_overlap = int(e.get("CHUNK_OVERLAP", "64"))
    if chunk_tokens <= 0 or not (0 <= chunk_overlap < chunk_tokens):
        raise ConfigError("CHUNK_TOKENS must be > 0 and CHUNK_OVERLAP in [0, CHUNK_TOKENS)")

    return Settings(
        api_key=api_key,
        store_display_name=e.get("FILE_SEARCH_STORE_DISPLAY_NAME", "optisigns-support-docs"),
        embedding_model=e.get("EMBEDDING_MODEL", "models/gemini-embedding-001"),
        model=e.get("GEMINI_MODEL", "gemini-helium"),
        fallback_model=e.get("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"),
        chunk_tokens=chunk_tokens,
        chunk_overlap=chunk_overlap,
        zendesk_base=e.get("ZENDESK_BASE", "https://support.optisigns.com").rstrip("/"),
        zendesk_locale=e.get("ZENDESK_LOCALE", "en-us"),
        docs_dir=Path(e.get("DOCS_DIR", "docs")),
        state_path=Path(e.get("STATE_PATH", "state/index.json")),
        reports_dir=Path(e.get("REPORTS_DIR", "reports")),
    )
