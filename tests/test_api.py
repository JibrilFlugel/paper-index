"""Tests for the Vercel function in api/ask.py (the handler, not the platform)."""

import importlib.util
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from kb.chat import ChatAnswer
from kb.web import ChatApp

API_FILE = Path(__file__).resolve().parents[1] / "api" / "ask.py"


def load_module():
    spec = importlib.util.spec_from_file_location("api_ask", API_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_app(answer_text="hello"):
    calls = []

    def ask_fn(question):
        calls.append(question)
        return ChatAnswer(text=answer_text, sources=[], article_urls=[], model="m")

    return ChatApp(ask_fn, log=lambda m: None), calls


def test_import_does_not_require_env():
    module = load_module()
    assert module._app is None  # nothing built at import time


def test_store_name_from_prefers_env():
    module = load_module()
    settings = SimpleNamespace(state_path=Path("/nonexistent"))
    assert module.store_name_from(settings, env={"FILE_SEARCH_STORE": " fileSearchStores/x "}) == "fileSearchStores/x"


def test_store_name_from_reads_state(tmp_path):
    module = load_module()
    state_file = tmp_path / "index.json"
    state_file.write_text(json.dumps({"store_name": "fileSearchStores/from-state", "articles": {}}), encoding="utf-8")
    settings = SimpleNamespace(state_path=state_file)
    assert module.store_name_from(settings, env={}) == "fileSearchStores/from-state"


def test_store_name_from_explains_missing_config(tmp_path):
    import pytest
    module = load_module()
    settings = SimpleNamespace(state_path=tmp_path / "missing.json")
    with pytest.raises(RuntimeError) as error:
        module.store_name_from(settings, env={})
    assert "FILE_SEARCH_STORE" in str(error.value)


def test_rate_limiter_slides():
    module = load_module()
    module._hits.clear()
    assert not any(module.rate_limited("1.2.3.4", now=100.0 + i) for i in range(10))
    assert module.rate_limited("1.2.3.4", now=110.0)
    assert not module.rate_limited("5.6.7.8", now=110.0)  # other address unaffected
    assert not module.rate_limited("1.2.3.4", now=161.0)  # window drained


def test_rate_limiter_isolated_and_reset():
    module = load_module()
    module._hits.clear()
    for i in range(10):
        assert not module.rate_limited("a", now=float(i))
    assert module.rate_limited("a", now=9.5)


def serve_handler(module):
    server = ThreadingHTTPServer(("127.0.0.1", 0), module.handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def request(url, payload=None, method="GET", headers=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_handler_get_health_and_post_ask(monkeypatch):
    module = load_module()
    app, calls = fake_app("answer text")
    module._app = app
    module._meta.update(model="gemini-test", store="fileSearchStores/t")
    module._hits.clear()
    server, thread = serve_handler(module)
    port = server.server_address[1]
    try:
        status, body = request(f"http://127.0.0.1:{port}/api/ask", method="GET")
        assert status == 200 and body == {"ok": True, "model": "gemini-test", "store": "fileSearchStores/t"}

        status, body = request(f"http://127.0.0.1:{port}/api/ask", method="POST",
                               payload={"question": "How do I add a YouTube video?"})
        assert status == 200 and body["text"] == "answer text" and calls == ["How do I add a YouTube video?"]

        status, body = request(f"http://127.0.0.1:{port}/api/ask", method="POST", payload={"question": ""})
        assert status == 400

        status, _ = request(f"http://127.0.0.1:{port}/other", method="GET")
        assert status == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_handler_reports_missing_config_as_500():
    module = load_module()

    def broken():
        raise RuntimeError("GEMINI_API_KEY is not set")

    module.get_app = broken
    server, thread = serve_handler(module)
    port = server.server_address[1]
    try:
        status, body = request(f"http://127.0.0.1:{port}/api/ask", method="GET")
        assert status == 500 and "GEMINI_API_KEY" in body["error"]
        status, body = request(f"http://127.0.0.1:{port}/api/ask", method="POST", payload={"question": "q"})
        assert status == 500 and "GEMINI_API_KEY" in body["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_handler_rate_limits_per_forwarded_address(monkeypatch):
    module = load_module()
    module._app, _ = fake_app()
    module._hits.clear()
    server, thread = serve_handler(module)
    port = server.server_address[1]
    try:
        for _ in range(10):
            status, _ = request(f"http://127.0.0.1:{port}/api/ask", method="POST",
                                payload={"question": "q"}, headers={"X-Forwarded-For": "203.0.113.5, 10.0.0.1"})
            assert status == 200
        status, body = request(f"http://127.0.0.1:{port}/api/ask", method="POST",
                               payload={"question": "q"}, headers={"X-Forwarded-For": "203.0.113.5"})
        assert status == 429 and "too many" in body["error"]
        status, _ = request(f"http://127.0.0.1:{port}/api/ask", method="POST",
                            payload={"question": "q"}, headers={"X-Forwarded-For": "198.51.100.9"})
        assert status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
