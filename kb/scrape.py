"""Scrape: read the source, convert every article, optionally write docs/."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .html_md import HEADER_MIN_CHARS, render_article
from .slug import filename_for
from .zendesk import Article, ZendeskSource


@dataclass(frozen=True)
class ScrapeItem:
    article: Article
    filename: str
    markdown: str
    sha256: str
    body_chars: int

    @property
    def thin(self) -> bool:
        return self.body_chars < 120


@dataclass(frozen=True)
class ScrapeResult:
    items: list[ScrapeItem]
    pages: int
    sections: dict[str, str]
    drafts_skipped: int
    total_seen: int


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def collect(source: ZendeskSource, settings: Settings, limit: int | None = None) -> ScrapeResult:
    """Fetch every non-draft article and convert it to Markdown."""
    articles, pages = source.list_articles()
    sections = source.list_sections()
    drafts = [a for a in articles if a.draft]
    published = sorted((a for a in articles if not a.draft), key=lambda a: a.id)
    if limit is not None:
        published = published[:max(limit, 0)]

    items: list[ScrapeItem] = []
    for article in published:
        text, body = render_article(article, sections.get(article.section_id or ""), settings.zendesk_base)
        items.append(ScrapeItem(
            article=article,
            filename=filename_for(article.id, article.title),
            markdown=text,
            sha256=sha256_text(text),
            body_chars=len(body),
        ))
    return ScrapeResult(items=items, pages=pages, sections=sections,
                        drafts_skipped=len(drafts), total_seen=len(articles))


def write_docs(items: list[ScrapeItem], docs_dir: Path) -> list[str]:
    """Write every item to docs/<filename>.md and return the filenames written."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for item in items:
        (docs_dir / item.filename).write_text(item.markdown, encoding="utf-8")
        written.append(item.filename)
    return written
