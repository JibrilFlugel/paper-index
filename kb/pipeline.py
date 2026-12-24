"""Orchestration: scrape -> plan -> apply store/file ops -> report."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import scrape
from .config import Settings
from .delta import DeltaOptions, RemovalGuardError, plan
from .report import RunReport, estimate_chunks, utc_now_iso, write_report
from .state import Entry, State
from .store import Store, StoreNotVisibleError
from .zendesk import ZendeskSource

Log = Callable[[str], None]


def _default_log(message: str) -> None:
    print(message, flush=True)


@dataclass
class RunOptions:
    dry_run: bool = False
    limit: int | None = None
    simulate_update: str | None = None
    allow_mass_removal: bool = False
    workers: int = 1
    reset_state: bool = False


def run(settings: Settings, source: ZendeskSource, store: Store | None,
        docs_dir: Path, reports_dir: Path, options: RunOptions | None = None,
        log: Log = _default_log) -> RunReport:
    opts = options or RunOptions()
    started = time.monotonic()
    mode = "dry-run" if opts.dry_run else "live"
    if not opts.dry_run and store is None:
        raise ValueError("a store is required unless dry_run is set")

    scraped = scrape.collect(source, settings, limit=opts.limit)
    log(f"scraped {len(scraped.items)} of {scraped.total_seen} articles ({scraped.pages} pages)")
    state = State.load(settings.state_path)

    if opts.reset_state:
        log(f"reset-state: discarding {len(state.articles)} state entries (store {state.store_name or '-'})")
        state = State()
        if not opts.dry_run:
            state.save(settings.state_path)

    if opts.simulate_update:
        target = state.articles.get(str(opts.simulate_update))
        if target is None:
            raise ValueError(f"--simulate-update: article {opts.simulate_update} is not in the state")
        target.sha256 = ""
        log(f"simulate-update: forcing article {opts.simulate_update} through the update path")

    if not opts.dry_run:
        assert store is not None
        try:
            state.store_name = store.ensure_store(state.store_name,
                                                  require_existing=bool(state.articles))
        except StoreNotVisibleError as error:
            log(f"ERROR: {error}")
            return _finish(_failure_report(settings, scraped, state, mode, started, str(error)),
                           reports_dir, opts, log)
        log(f"store: {state.store_name}")

    try:
        delta = plan(scraped.items, state, DeltaOptions(
            partial=opts.limit is not None, allow_mass_removal=opts.allow_mass_removal))
    except RemovalGuardError as error:
        log(f"ERROR: {error}")
        return _finish(_failure_report(settings, scraped, state, mode, started, str(error)),
                       reports_dir, opts, log)

    counts = {"added": len(delta.added), "updated": len(delta.updated),
              "skipped": len(delta.skipped_ids), "removed": len(delta.removed_ids)}
    log(f"plan: added={counts['added']} updated={counts['updated']} "
        f"skipped={counts['skipped']} removed={counts['removed']}")

    by_id = {item.article.id: item for item in scraped.items}
    changes: list[dict] = []
    if not opts.dry_run:
        docs_dir.mkdir(parents=True, exist_ok=True)

    # 1. Removals (sequential: they are rare and touch docs/ and the store together)
    for article_id in delta.removed_ids:
        entry = state.articles[article_id]
        changes.append({"id": article_id, "title": entry.title, "op": "removed"})
        if opts.dry_run:
            continue
        assert store is not None
        store.delete(entry.doc_name)
        stale = docs_dir / entry.filename
        if stale.exists():
            stale.unlink()
        state.drop(article_id)
        state.save(settings.state_path)
        log(f"removed {article_id} {entry.title[:60]}")

    # 2. Adds and updates (optionally concurrent; state is saved after each success)
    lock = threading.Lock()
    done_counter = {"n": 0}
    total_ops = len(delta.added) + len(delta.updated)

    def apply_op(item: scrape.ScrapeItem, kind: str) -> dict:
        article_id = item.article.id
        path = docs_dir / item.filename
        prior = state.articles.get(article_id)
        if not opts.dry_run:
            path.write_text(item.markdown, encoding="utf-8")
            if prior is not None and prior.filename != item.filename:
                old_file = docs_dir / prior.filename
                if old_file.exists():
                    old_file.unlink()
            assert store is not None
            if prior is not None:
                store.delete(prior.doc_name)
            doc_name = store.upload(path, article_id, item.article.url, item.sha256)
            new_entry = _entry_for(item, doc_name)
            with lock:
                state.put(article_id, new_entry)
                state.save(settings.state_path)
                done_counter["n"] += 1
                log(f"[{done_counter['n']}/{total_ops}] {kind} {article_id} -> {doc_name}")
        else:
            with lock:
                done_counter["n"] += 1
        return {"id": article_id, "title": item.article.title, "op": kind}

    ops: list[tuple[scrape.ScrapeItem, str]] = (
        [(item, "added") for item in delta.added] + [(item, "updated") for item in delta.updated])
    if opts.workers > 1 and ops and not opts.dry_run:
        with ThreadPoolExecutor(max_workers=opts.workers) as pool:
            changes.extend(pool.map(lambda pair: apply_op(*pair), ops))
    else:
        for pair in ops:
            changes.append(apply_op(*pair))

    # 3. Skipped: make sure every docs/ file exists, refresh metadata-only entries
    for article_id in delta.skipped_ids:
        if opts.dry_run:
            continue
        item = by_id[article_id]
        path = docs_dir / item.filename
        if not path.exists():
            path.write_text(item.markdown, encoding="utf-8")
    for article_id in delta.metadata_only_ids:
        item = by_id[article_id]
        entry = state.articles[article_id]
        entry.updated_at = item.article.updated_at
        entry.title = item.article.title
    if delta.metadata_only_ids and not opts.dry_run:
        state.save(settings.state_path)

    orphans_deleted = 0
    documents = len(state.articles)
    if not opts.dry_run and store is not None:
        documents, orphans_deleted = _reconcile(store, state, log)
    chunks = sum(estimate_chunks(item.markdown, settings.chunk_tokens, settings.chunk_overlap)
                 for item in scraped.items)

    report = RunReport(
        run_at=utc_now_iso(), mode=mode, duration_s=time.monotonic() - started,
        articles_seen=scraped.total_seen, pages=scraped.pages, drafts_skipped=scraped.drafts_skipped,
        counts=counts, store_name=state.store_name, documents_in_store=documents,
        files_embedded=documents, chunks_estimated_total=chunks,
        chunk_tokens=settings.chunk_tokens, chunk_overlap=settings.chunk_overlap,
        changes=changes[:100], orphans_deleted=orphans_deleted,
        thin_bodies=[i.article.id for i in scraped.items if i.thin][:20], ok=True,
    )
    return _finish(report, reports_dir, opts, log)


def _reconcile(store: Store, state: State, log: Log) -> tuple[int, int]:
    """Delete documents for known articles that state no longer points at.

    A run killed between upload and state save leaves an orphan document for an
    article whose state entry already names a different document; remove those so
    the store holds exactly one document per article.
    """
    documents = store.list_documents()
    known = {entry.doc_name for entry in state.articles.values()}
    orphans = [doc for doc in documents
               if doc.name not in known and doc.metadata.get("article_id") in state.articles]
    for doc in orphans:
        store.delete(doc.name)
        log(f"reconcile: deleted orphan document {doc.name}")
    return len(documents) - len(orphans), len(orphans)


def _entry_for(item: scrape.ScrapeItem, doc_name: str) -> Entry:
    return Entry(sha256=item.sha256, filename=item.filename, doc_name=doc_name,
                 url=item.article.url, title=item.article.title,
                 updated_at=item.article.updated_at)


def _failure_report(settings: Settings, scraped: scrape.ScrapeResult, state: State,
                    mode: str, started: float, error: str) -> RunReport:
    zero = {"added": 0, "updated": 0, "skipped": 0, "removed": 0}
    return RunReport(
        run_at=utc_now_iso(), mode=mode, duration_s=time.monotonic() - started,
        articles_seen=scraped.total_seen, pages=scraped.pages, drafts_skipped=scraped.drafts_skipped,
        counts=zero, store_name=state.store_name, documents_in_store=len(state.articles),
        files_embedded=len(state.articles), chunks_estimated_total=0,
        chunk_tokens=settings.chunk_tokens, chunk_overlap=settings.chunk_overlap,
        ok=False, error=error,
    )


def _finish(report: RunReport, reports_dir: Path, opts: RunOptions, log: Log) -> RunReport:
    if not opts.dry_run:
        path = write_report(reports_dir, report)
        log(f"report: {path}")
    for line in report.summary_lines():
        log(line)
    return report
