import json

from kb.config import Settings
from kb.pipeline import RunOptions, run
from kb.state import Entry, State
from kb.store import StoreDoc
from kb.zendesk import ZendeskSource

BASE = "https://support.example.com"


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200
        self.headers = {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


class FakeHTTP:
    def __init__(self, responses):
        self.responses = list(responses)

    def get(self, url, **kwargs):
        return self.responses.pop(0)


class FakeStore:
    def __init__(self):
        self.store_name = "fileSearchStores/fake"
        self.docs = {}
        self.uploads = []
        self.deletes = []
        self.counter = 0

    def ensure_store(self, preferred="", require_existing=False):
        self.seen_preferred = preferred
        self.seen_require_existing = require_existing
        return self.store_name

    def upload(self, md_path, article_id, url, sha256):
        self.counter += 1
        name = f"{self.store_name}/documents/doc-{self.counter}"
        self.docs[name] = {"article_id": article_id, "url": url, "sha": sha256, "path": str(md_path)}
        self.uploads.append(article_id)
        return name

    def delete(self, doc_name):
        self.deletes.append(doc_name)
        self.docs.pop(doc_name, None)

    def list_documents(self):
        return [StoreDoc(name=k, display_name=v["url"], metadata={"article_id": v["article_id"]})
                for k, v in self.docs.items()]


def raw(article_id, title="Title", body="<p>" + "x" * 200 + "</p>", updated_at="2026-12-11T18:06:45Z"):
    return {"id": article_id, "title": title, "html_url": f"{BASE}/hc/en-us/articles/{article_id}",
            "body": body, "updated_at": updated_at, "section_id": 7, "draft": False}


def make_source(articles):
    http = FakeHTTP([
        FakeResponse({"articles": articles, "next_page": None}),
        FakeResponse({"sections": [{"id": 7, "name": "S"}], "next_page": None}),
    ])
    return ZendeskSource(BASE, "en-us", http=http)


def make_settings(tmp_path) -> Settings:
    return Settings(
        api_key="test", store_display_name="store", embedding_model="models/gemini-embedding-001",
        model="gemini-helium", chunk_tokens=512, chunk_overlap=64,
        zendesk_base=BASE, zendesk_locale="en-us",
        docs_dir=tmp_path / "docs", state_path=tmp_path / "state/index.json",
        reports_dir=tmp_path / "reports",
    )


def quiet(message):
    pass


def do_run(tmp_path, articles, store, **opts):
    settings = make_settings(tmp_path)
    report = run(settings, make_source(articles), store,
                 docs_dir=settings.docs_dir, reports_dir=settings.reports_dir,
                 options=RunOptions(**opts), log=quiet)
    return settings, report


def test_first_run_adds_everything(tmp_path):
    store = FakeStore()
    settings, report = do_run(tmp_path, [raw(1), raw(2)], store)
    assert report.ok and report.counts == {"added": 2, "updated": 0, "skipped": 0, "removed": 0}
    assert store.uploads == ["1", "2"]
    assert report.documents_in_store == 2
    state = State.load(settings.state_path)
    assert set(state.articles) == {"1", "2"}
    assert sorted(p.name for p in settings.docs_dir.iterdir()) == ["title-1.md", "title-2.md"]
    assert json.loads((settings.reports_dir / "last-run.json").read_text())["counts"]["added"] == 2


def test_second_run_is_all_skipped(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1), raw(2)], store)
    settings, report = do_run(tmp_path, [raw(1), raw(2)], store)
    assert report.counts == {"added": 0, "updated": 0, "skipped": 2, "removed": 0}
    assert store.uploads == ["1", "2"] and store.deletes == []


def test_changed_article_replaces_document(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1), raw(2)], store)
    old_doc = State.load(make_settings(tmp_path).state_path).articles["1"].doc_name
    settings, report = do_run(
        tmp_path, [raw(1, body="<p>" + "y" * 200 + "</p>", updated_at="2026-12-12T00:00:00Z"), raw(2)], store)
    assert report.counts == {"added": 0, "updated": 1, "skipped": 1, "removed": 0}
    assert store.deletes == [old_doc]
    assert store.uploads == ["1", "2", "1"]
    state = State.load(settings.state_path)
    assert state.articles["1"].doc_name != old_doc
    assert "yyyy" in (settings.docs_dir / "title-1.md").read_text()


def test_removed_article_is_deleted_from_store_and_docs(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1), raw(2)], store)
    settings, report = do_run(tmp_path, [raw(1)], store)
    assert report.counts["removed"] == 1
    assert len(store.deletes) == 1
    assert set(State.load(settings.state_path).articles) == {"1"}
    assert not (settings.docs_dir / "title-2.md").exists()


def test_dry_run_writes_nothing_and_uploads_nothing(tmp_path):
    store = FakeStore()
    settings, report = do_run(tmp_path, [raw(1), raw(2)], store, dry_run=True)
    assert report.mode == "dry-run" and report.counts["added"] == 2
    assert store.uploads == []
    assert not settings.state_path.exists()
    assert not settings.docs_dir.exists()
    assert not settings.reports_dir.exists()


def test_simulate_update_forces_update_path(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1), raw(2)], store)
    _, report = do_run(tmp_path, [raw(1), raw(2)], store, simulate_update="1")
    assert report.counts == {"added": 0, "updated": 1, "skipped": 1, "removed": 0}
    assert len(store.deletes) == 1 and store.uploads == ["1", "2", "1"]


def test_limit_run_does_not_remove_unseen_articles(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1), raw(2)], store)
    _, report = do_run(tmp_path, [raw(1), raw(2)], store, limit=1)
    assert report.counts["removed"] == 0 and report.counts["skipped"] == 1
    assert set(State.load(make_settings(tmp_path).state_path).articles) == {"1", "2"}


def test_mass_removal_aborts_with_failed_report(tmp_path):
    store = FakeStore()
    settings = make_settings(tmp_path)
    seed = State(store_name=store.store_name)
    for i in range(20):
        seed.put(str(i), Entry(
            sha256="x", filename=f"f-{i}.md", doc_name=f"doc-{i}", url="u", title="t",
            updated_at="2026-12-11T18:06:45Z"))
    seed.save(settings.state_path)
    _, report = do_run(tmp_path, [raw(1)], store)
    assert report.ok is False and "refusing to remove" in (report.error or "")
    assert store.deletes == []


def test_parallel_workers_upload_everything_once(tmp_path):
    store = FakeStore()
    _, report = do_run(tmp_path, [raw(1), raw(2), raw(3), raw(4)], store, workers=4)
    assert report.counts == {"added": 4, "updated": 0, "skipped": 0, "removed": 0}
    assert sorted(store.uploads) == ["1", "2", "3", "4"]
    assert len(State.load(make_settings(tmp_path).state_path).articles) == 4


def test_reconcile_deletes_orphans_for_known_articles_only(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1)], store)
    store.docs["fileSearchStores/fake/documents/orphan-known"] = {
        "article_id": "1", "url": "u", "sha": "x", "path": "p"}
    store.docs["fileSearchStores/fake/documents/orphan-unknown"] = {
        "article_id": "999", "url": "u", "sha": "x", "path": "p"}
    _, report = do_run(tmp_path, [raw(1)], store)
    assert report.orphans_deleted == 1
    assert store.deletes == ["fileSearchStores/fake/documents/orphan-known"]
    names = sorted(d.name for d in store.list_documents())
    assert any("orphan-unknown" in n for n in names)
    assert not any("orphan-known" in n for n in names)
    assert report.documents_in_store == 2


class InvisibleStore(FakeStore):
    """Simulates a key that cannot see the store named in state."""

    def ensure_store(self, preferred="", require_existing=False):
        from kb.store import StoreNotVisibleError
        raise StoreNotVisibleError(f"state expects file search store {preferred} but this API key cannot see it")


def test_store_not_visible_fails_loudly(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1)], store)
    other = InvisibleStore()
    _, report = do_run(tmp_path, [raw(1)], other)
    assert report.ok is False
    assert "cannot see it" in (report.error or "")
    assert other.uploads == []


def test_reset_state_reingests_everything(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1), raw(2)], store)
    _, report = do_run(tmp_path, [raw(1), raw(2)], store, reset_state=True)
    assert report.counts == {"added": 2, "updated": 0, "skipped": 0, "removed": 0}
    assert store.uploads == ["1", "2", "1", "2"]
    assert set(State.load(make_settings(tmp_path).state_path).articles) == {"1", "2"}


def test_ensure_store_requires_existing_only_when_state_has_articles(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [], store)
    assert store.seen_require_existing is False
    do_run(tmp_path, [raw(1)], store)
    assert store.seen_require_existing is False  # state is still empty before the first upload
    do_run(tmp_path, [raw(1)], store)
    assert store.seen_require_existing is True


def test_title_change_renames_docs_file(tmp_path):
    store = FakeStore()
    do_run(tmp_path, [raw(1, title="Old Name")], store)
    settings, report = do_run(tmp_path, [raw(1, title="New Name")], store)
    assert report.counts["updated"] == 1
    names = sorted(p.name for p in settings.docs_dir.iterdir())
    assert names == ["new-name-1.md"]


def test_skipped_article_restores_missing_docs_file(tmp_path):
    store = FakeStore()
    settings, _ = do_run(tmp_path, [raw(1)], store)
    (settings.docs_dir / "title-1.md").unlink()
    do_run(tmp_path, [raw(1)], store)
    assert (settings.docs_dir / "title-1.md").exists()
    assert store.uploads == ["1"]
