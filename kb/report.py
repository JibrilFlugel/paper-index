"""Run report: counts, chunk estimate, stdout summary, files on disk."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class RunReport:
    run_at: str
    mode: str
    duration_s: float
    articles_seen: int
    pages: int
    drafts_skipped: int
    counts: dict[str, int]
    store_name: str
    documents_in_store: int
    files_embedded: int
    chunks_estimated_total: int
    chunk_tokens: int
    chunk_overlap: int
    chunk_count_method: str = "client-side estimate (4 chars/token)"
    changes: list[dict] = field(default_factory=list)
    orphans_deleted: int = 0
    remove_risk: list[str] = field(default_factory=list)
    thin_bodies: list[str] = field(default_factory=list)
    ok: bool = True
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    def summary_lines(self) -> list[str]:
        counts = self.counts
        lines = [
            f"run_at: {self.run_at}",
            f"mode: {self.mode}",
            f"source: articles_seen={self.articles_seen} pages={self.pages} drafts_skipped={self.drafts_skipped}",
            f"delta: added={counts.get('added', 0)} updated={counts.get('updated', 0)} "
            f"skipped={counts.get('skipped', 0)} removed={counts.get('removed', 0)}",
            f"store: {self.store_name or '-'} documents={self.documents_in_store}",
            f"embedding: files_in_store={self.files_embedded} chunks_estimated={self.chunks_estimated_total} "
            f"(chunk_tokens={self.chunk_tokens}, overlap={self.chunk_overlap}, {self.chunk_count_method})",
            f"reconcile: orphans_deleted={self.orphans_deleted}",
            f"duration_s: {self.duration_s:.1f}",
            f"ok: {str(self.ok).lower()}",
        ]
        if self.error:
            lines.append(f"error: {self.error}")
        return lines


def estimate_chunks(text: str, chunk_tokens: int, overlap: int) -> int:
    """Client-side estimate: ~4 chars per token, fixed whitespace chunks with overlap."""
    tokens = max(1, math.ceil(len(text) / 4))
    if tokens <= chunk_tokens:
        return 1
    stride = max(1, chunk_tokens - overlap)
    return 1 + math.ceil((tokens - chunk_tokens) / stride)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_report(reports_dir: Path, report: RunReport) -> Path:
    """Write reports/last-run.json and append one line to reports/history.jsonl."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report.to_dict(), indent=1, sort_keys=True) + "\n"
    last = reports_dir / "last-run.json"
    last.write_text(payload, encoding="utf-8")
    with (reports_dir / "history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(report.to_dict(), sort_keys=True) + "\n")
    return last
