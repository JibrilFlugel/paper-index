import pytest

from kb.delta import DeltaOptions, RemovalGuardError, plan
from kb.scrape import ScrapeItem
from kb.state import Entry, State
from kb.zendesk import Article


def item(article_id, sha, updated_at="2026-12-11T18:06:45Z"):
    article = Article(id=str(article_id), title=f"T{article_id}", url=f"https://x/{article_id}",
                      body_html="<p>x</p>", updated_at=updated_at, section_id=None, draft=False)
    return ScrapeItem(article=article, filename=f"t{article_id}-{article_id}.md",
                      markdown=f"# T{article_id}\n", sha256=sha, body_chars=120)


def entry(sha, updated_at="2026-12-11T18:06:45Z"):
    return Entry(sha256=sha, filename="f.md", doc_name="doc", url="https://x/1", title="T", updated_at=updated_at)


def test_new_articles_are_added():
    p = plan([item(1, "a"), item(2, "b")], State())
    assert [i.article.id for i in p.added] == ["1", "2"]
    assert p.updated == [] and p.removed_ids == []


def test_same_hash_is_skipped():
    state = State(articles={"1": entry("a")})
    p = plan([item(1, "a")], state)
    assert p.skipped_ids == ["1"] and p.added == [] and p.updated == []


def test_same_hash_with_newer_timestamp_is_metadata_only():
    state = State(articles={"1": entry("a", "2026-01-01T00:00:00Z")})
    p = plan([item(1, "a", "2026-12-11T18:06:45Z")], state)
    assert p.skipped_ids == ["1"] and p.metadata_only_ids == ["1"] and p.updated == []


def test_changed_hash_is_updated():
    state = State(articles={"1": entry("a")})
    p = plan([item(1, "b")], state)
    assert [i.article.id for i in p.updated] == ["1"] and p.skipped_ids == []


def test_missing_from_listing_is_removed():
    state = State(articles={"1": entry("a"), "2": entry("b")})
    p = plan([item(1, "a")], state)
    assert p.removed_ids == ["2"]


def test_partial_plan_never_removes():
    state = State(articles={"1": entry("a"), "2": entry("b")})
    p = plan([item(1, "a")], state, DeltaOptions(partial=True))
    assert p.removed_ids == []


def test_mass_removal_guard_raises():
    state = State(articles={str(i): entry("x") for i in range(20)})
    with pytest.raises(RemovalGuardError):
        plan([item(0, "x")], state)


def test_mass_removal_guard_can_be_overridden():
    state = State(articles={str(i): entry("x") for i in range(20)})
    p = plan([item(0, "x")], state, DeltaOptions(allow_mass_removal=True))
    assert len(p.removed_ids) == 19


def test_small_state_is_not_guarded():
    state = State(articles={"1": entry("a"), "2": entry("b")})
    p = plan([], state)
    assert p.removed_ids == ["1", "2"]
