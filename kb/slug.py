"""Stable, filesystem-safe slugs for article filenames."""

from __future__ import annotations

import re
import unicodedata


def slugify(title: str, max_len: int = 60) -> str:
    """ASCII slug from an arbitrary title. Never empty, never ends in '-'."""
    ascii_text = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    slug = slug[:max_len].strip("-")
    return slug or "article"


def filename_for(article_id: str, title: str) -> str:
    """`<slug>-<article_id>.md`: unique per article, stable when the title changes."""
    return f"{slugify(title)}-{article_id}.md"
