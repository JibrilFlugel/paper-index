"""Delta state kept in state/index.json: article_id -> what the store already has."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

STATE_VERSION = 1


@dataclass
class Entry:
    sha256: str
    filename: str
    doc_name: str
    url: str
    title: str
    updated_at: str


@dataclass
class State:
    store_name: str = ""
    articles: dict[str, Entry] = field(default_factory=dict)
    version: int = STATE_VERSION

    @classmethod
    def load(cls, path: Path) -> "State":
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        articles = {str(k): Entry(**v) for k, v in (data.get("articles") or {}).items()}
        return cls(store_name=data.get("store_name", ""), articles=articles,
                   version=int(data.get("version", STATE_VERSION)))

    def save(self, path: Path) -> None:
        """Atomic write so an interrupted run leaves the previous state intact."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "store_name": self.store_name,
            "articles": {k: asdict(self.articles[k]) for k in sorted(self.articles)},
        }
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".state-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=1, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, path)

    def put(self, article_id: str, entry: Entry) -> None:
        self.articles[str(article_id)] = entry

    def drop(self, article_id: str) -> None:
        self.articles.pop(str(article_id), None)
