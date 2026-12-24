import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from kb.chat import ChatAnswer
from kb.web import MAX_QUESTION_CHARS, ChatApp, make_handler


def make_app(tmp_path, answer=None, fail=None):
    ui = tmp_path / "index.html"
    ui.write_text("<!doctype html><h1>ui</h1>", encoding="utf-8")
    calls = []

    def ask_fn(question):
        calls.append(question)
        if fail:
            raise RuntimeError(fail)
        return answer or ChatAnswer(text="hello", sources=[("t", "https://x/1")],
                                    article_urls=["https://x/1"], model="m")

    return ChatApp(ask_fn, ui_file=ui, log=lambda m: None), calls


def post(app, payload, raw=None):
    body = raw if raw is not None else json.dumps(payload).encode("utf-8")
    return app.handle("POST", "/api/ask", body)


def decode(response):
    return json.loads(response.body.decode("utf-8"))


def test_get_root_serves_ui_file(tmp_path):
    app, _ = make_app(tmp_path)
    response = app.handle("GET", "/")
    assert response.status == 200 and response.content_type.startswith("text/html")
    assert b"<h1>ui</h1>" in response.body


def test_missing_ui_file_returns_500(tmp_path):
    app, _ = make_app(tmp_path)
    app.ui_file = tmp_path / "gone.html"
    assert app.handle("GET", "/").status == 500


def test_health(tmp_path):
    app, _ = make_app(tmp_path)
    response = app.handle("GET", "/health")
    assert response.status == 200 and decode(response) == {"ok": True}


def test_ask_happy_path(tmp_path):
    app, calls = make_app(tmp_path)
    response = post(app, {"question": "  How do I add a YouTube video?  "})
    assert response.status == 200
    assert calls == ["How do I add a YouTube video?"]
    payload = decode(response)
    assert payload["text"] == "hello" and payload["article_urls"] == ["https://x/1"]
    assert payload["sources"] == [{"title": "t", "uri": "https://x/1"}]


def test_invalid_json_is_400(tmp_path):
    app, calls = make_app(tmp_path)
    response = post(app, None, raw=b"{not json")
    assert response.status == 400 and "JSON" in decode(response)["error"]
    assert calls == []


def test_non_object_json_is_400(tmp_path):
    app, _ = make_app(tmp_path)
    assert post(app, None, raw=b"[1, 2]").status == 400


def test_empty_question_is_400(tmp_path):
    app, calls = make_app(tmp_path)
    response = post(app, {"question": "   "})
    assert response.status == 400 and "required" in decode(response)["error"]
    assert calls == []


def test_too_long_question_is_413(tmp_path):
    app, calls = make_app(tmp_path)
    response = post(app, {"question": "x" * (MAX_QUESTION_CHARS + 1)})
    assert response.status == 413
    assert calls == []


def test_unknown_path_is_404(tmp_path):
    app, _ = make_app(tmp_path)
    assert app.handle("GET", "/nope").status == 404
    assert app.handle("DELETE", "/api/ask").status == 404


def test_ask_failure_is_502_with_reason(tmp_path):
    app, _ = make_app(tmp_path, fail="quota exhausted")
    response = post(app, {"question": "q"})
    assert response.status == 502
    assert "quota exhausted" in decode(response)["error"]


def test_query_string_is_ignored_for_routing(tmp_path):
    app, _ = make_app(tmp_path)
    assert app.handle("GET", "/?v=1").status == 200


def test_live_http_roundtrip(tmp_path):
    app, calls = make_app(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as res:
            assert json.loads(res.read())["ok"] is True
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as res:
            assert b"<h1>ui</h1>" in res.read()

        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/ask",
            data=json.dumps({"question": "How do I add a YouTube video?"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as res:
            payload = json.loads(res.read())
            assert payload["text"] == "hello"
        assert calls == ["How do I add a YouTube video?"]

        bad = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/ask", data=b"{}",
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(bad, timeout=5)
            raise AssertionError("expected HTTP 400")
        except urllib.error.HTTPError as error:
            assert error.code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
