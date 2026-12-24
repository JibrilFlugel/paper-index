"""Pure delta logic: compare fresh articles with state -> what to add/update/skip/remove."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .scrape import ScrapeItem
from .state import State

DEFAULT_MASS_REMOVAL_LIMIT = 0.10


class RemovalGuardError(RuntimeError):
    """Raised when a suspiciously large share of known articles would be removed."""


@dataclass(frozen=True)
class DeltaOptions:
    partial: bool = False                 # limited run: never treat unseen articles as removed
    allow_mass_removal: bool = False
    mass_removal_limit: float = DEFAULT_MASS_REMOVAL_LIMIT


@dataclass(frozen=True)
class Plan:
    added: list[ScrapeItem]
    updated: list[ScrapeItem]
    removed_ids: list[str]
    skipped_ids: list[str]
    metadata_only_ids: list[str]         # same content hash, newer updated_at


def plan(items: Iterable[ScrapeItem], state: State, options: DeltaOptions | None = None) -> Plan:
    """Content hash is the truth; updated_at only explains why a skip happened."""
    options = options or DeltaOptions()
    added: list[ScrapeItem] = []
    updated: list[ScrapeItem] = []
    skipped: list[str] = []
    metadata_only: list[str] = []
    seen: set[str] = set()

    for item in items:
        article_id = item.article.id
        seen.add(article_id)
        entry = state.articles.get(article_id)
        if entry is None:
            added.append(item)
        elif entry.sha256 == item.sha256:
            skipped.append(article_id)
            if entry.updated_at != item.article.updated_at:
                metadata_only.append(article_id)
        else:
            updated.append(item)

    removed = [] if options.partial else sorted(set(state.articles) - seen)
    if removed:
        known = len(state.articles)
        threshold = max(1, int(known * options.mass_removal_limit))
        if not options.allow_mass_removal and len(removed) > threshold and known >= 10:
            raise RemovalGuardError(
                f"refusing to remove {len(removed)} of {known} articles "
                f"(>{options.mass_removal_limit:.0%}); re-run with --allow-mass-removal if intended"
            )
    return Plan(added=added, updated=updated, removed_ids=removed,
                skipped_ids=skipped, metadata_only_ids=metadata_only)
