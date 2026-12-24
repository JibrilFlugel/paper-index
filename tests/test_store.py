from pathlib import Path
from types import SimpleNamespace

import pytest

from kb import store as store_mod
from kb.store import document_name_from_operation, is_retryable, with_retry


def test_document_name_from_operation_with_document_attribute():
    op = SimpleNamespace(response=SimpleNamespace(name="fileSearchStores/s/documents/d1"))
    assert document_name_from_operation(op) == "fileSearchStores/s/documents/d1"


def test_document_name_from_operation_with_nested_document():
    op = SimpleNamespace(response=SimpleNamespace(document=SimpleNamespace(name="fileSearchStores/s/documents/d2")))
    assert document_name_from_operation(op) == "fileSearchStores/s/documents/d2"


def test_document_name_from_dict_response():
    op = SimpleNamespace(response={"document": {"name": "fileSearchStores/s/documents/d3"}})
    assert document_name_from_operation(op) == "fileSearchStores/s/documents/d3"


def test_document_name_from_operation_missing_returns_empty():
    assert document_name_from_operation(SimpleNamespace(response=None)) == ""
    assert document_name_from_operation(SimpleNamespace(response=SimpleNamespace(name="operations/abc"))) == ""


class FakeStoresApi:
    def __init__(self, stores):
        self._stores = list(stores)
        self.created = []

    def list(self):
        return iter(self._stores)

    def create(self, config):
        from types import SimpleNamespace
        store = SimpleNamespace(name=f"fileSearchStores/new-{len(self.created) + 1}",
                                display_name=config["display_name"])
        self.created.append(store)
        return store


class FakeClient:
    def __init__(self, stores):
        self.file_search_stores = FakeStoresApi(stores)


def make_store_adapter(stores):
    from kb.config import Settings
    from kb.store import GeminiFileSearchStore
    settings = Settings(api_key="k", store_display_name="optisigns-support-docs",
                        embedding_model="models/gemini-embedding-001", model="gemini-helium",
                        chunk_tokens=512, chunk_overlap=64, zendesk_base="https://x",
                        zendesk_locale="en-us", docs_dir=Path("docs"),
                        state_path=Path("state/index.json"), reports_dir=Path("reports"))
    client = FakeClient(stores)
    return GeminiFileSearchStore(client, settings, log=lambda m: None), client


def test_ensure_store_reuses_preferred_store():
    from types import SimpleNamespace
    adapter, client = make_store_adapter([SimpleNamespace(name="fileSearchStores/abc", display_name="other")])
    assert adapter.ensure_store("fileSearchStores/abc", require_existing=True) == "fileSearchStores/abc"
    assert client.file_search_stores.created == []


def test_ensure_store_matches_display_name():
    from types import SimpleNamespace
    adapter, client = make_store_adapter([
        SimpleNamespace(name="fileSearchStores/other", display_name="nope"),
        SimpleNamespace(name="fileSearchStores/mine", display_name="optisigns-support-docs"),
    ])
    assert adapter.ensure_store("fileSearchStores/gone", require_existing=True) == "fileSearchStores/mine"
    assert client.file_search_stores.created == []


def test_ensure_store_creates_when_nothing_matches_and_not_required():
    adapter, client = make_store_adapter([])
    assert adapter.ensure_store("", require_existing=False) == "fileSearchStores/new-1"
    assert len(client.file_search_stores.created) == 1


def test_ensure_store_raises_when_preferred_missing_and_required():
    import pytest
    from kb.store import StoreNotVisibleError
    adapter, client = make_store_adapter([SimpleNamespace(name="fileSearchStores/other", display_name="x")])
    with pytest.raises(StoreNotVisibleError):
        adapter.ensure_store("fileSearchStores/gone", require_existing=True)
    assert client.file_search_stores.created == []


def test_is_retryable_classifies_errors():
    assert is_retryable(RuntimeError("429 Resource exhausted")) is True
    assert is_retryable(RuntimeError("503 UNAVAILABLE")) is True
    assert is_retryable(ValueError("bad request")) is False


def test_with_retry_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr(store_mod.time, "sleep", lambda seconds: None)
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("429 rate limit")
        return "ok"

    assert with_retry(flaky, attempts=5, log=lambda m: None) == "ok"
    assert calls["n"] == 3


def test_with_retry_does_not_retry_non_retryable(monkeypatch):
    monkeypatch.setattr(store_mod.time, "sleep", lambda seconds: None)
    calls = {"n": 0}

    def bad():
        calls["n"] += 1
        raise ValueError("invalid argument")

    with pytest.raises(ValueError):
        with_retry(bad, attempts=5, log=lambda m: None)
    assert calls["n"] == 1


def test_with_retry_gives_up_after_attempts(monkeypatch):
    monkeypatch.setattr(store_mod.time, "sleep", lambda seconds: None)

    def always():
        raise RuntimeError("503 unavailable")

    with pytest.raises(RuntimeError):
        with_retry(always, attempts=2, log=lambda m: None)
