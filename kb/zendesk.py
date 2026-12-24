"""Read support articles from the Zendesk Help Center API (public, no auth)."""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    url: str
    body_html: str
    updated_at: str
    section_id: str | None
    draft: bool


def parse_article(raw: dict) -> Article:
    return Article(
        id=str(raw["id"]),
        title=(raw.get("title") or "").strip(),
        url=(raw.get("html_url") or "").strip(),
        body_html=raw.get("body") or "",
        updated_at=(raw.get("updated_at") or "").strip(),
        section_id=str(raw["section_id"]) if raw.get("section_id") is not None else None,
        draft=bool(raw.get("draft")),
    )


class ZendeskSource:
    """Paginated read access. `http` is injectable so tests never touch the network."""

    def __init__(self, base: str, locale: str, http: requests.Session | None = None, retries: int = 4):
        self.base = base.rstrip("/")
        self.locale = locale
        self.http = http if http is not None else requests.Session()
        self.retries = retries

    def _get(self, url: str) -> dict:
        last_error: Exception | None = None
        for attempt in range(self.retries):
            response = self.http.get(url, timeout=30, headers={"User-Agent": "paper-index/1.0"})
            status = getattr(response, "status_code", 200)
            if status == 429 or status >= 500:
                retry_after = response.headers.get("Retry-After") if getattr(response, "headers", None) else None
                time.sleep(float(retry_after) if retry_after else float(2 ** attempt))
                last_error = RuntimeError(f"HTTP {status} from {url}")
                continue
            response.raise_for_status()
            return response.json()
        raise RuntimeError(f"giving up on {url}: {last_error}")

    def _paginate(self, first_url: str, key: str) -> tuple[list[dict], int]:
        url: str | None = first_url
        rows: list[dict] = []
        pages = 0
        while url:
            data = self._get(url)
            pages += 1
            rows.extend(data.get(key, []))
            url = data.get("next_page")
        return rows, pages

    def list_articles(self) -> tuple[list[Article], int]:
        url = f"{self.base}/api/v2/help_center/{self.locale}/articles.json?per_page=100"
        rows, pages = self._paginate(url, "articles")
        return [parse_article(r) for r in rows], pages

    def list_sections(self) -> dict[str, str]:
        url = f"{self.base}/api/v2/help_center/{self.locale}/sections.json?per_page=100"
        rows, _ = self._paginate(url, "sections")
        return {str(s["id"]): (s.get("name") or "").strip() for s in rows}
