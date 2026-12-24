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
