"""Minimal web UI server: one page + one JSON endpoint. Standard library only."""

from __future__ import annotations

import json
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Callable

from .chat import ChatAnswer

UI_FILE = Path(__file__).resolve().parents[1] / "ui" / "index.html"
MAX_QUESTION_CHARS = 500


@dataclass(frozen=True)
class Response:
    status: int
    content_type: str
    body: bytes


def json_response(status: int, payload: dict) -> Response:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return Response(status, "application/json; charset=utf-8", body)


def text_response(status: int, text: str, content_type: str = "text/plain; charset=utf-8") -> Response:
    return Response(status, content_type, text.encode("utf-8"))


class ChatApp:
    """Transport-agnostic request handling so it can be tested without sockets."""

    def __init__(self, ask_fn: Callable[[str], ChatAnswer], ui_file: Path = UI_FILE,
                 log: Callable[[str], None] = print):
        self.ask_fn = ask_fn
        self.ui_file = ui_file
        self.log = log

    def handle(self, method: str, path: str, body: bytes = b"") -> Response:
        path = path.split("?", 1)[0]
        if method == "GET" and path in ("/", "/index.html"):
            try:
                page = self.ui_file.read_bytes()
            except OSError:
                return text_response(500, f"UI file missing: {self.ui_file}")
            return Response(200, "text/html; charset=utf-8", page)
        if method == "GET" and path == "/health":
            return json_response(200, {"ok": True})
        if method == "POST" and path == "/api/ask":
            return self._handle_ask(body)
        return json_response(404, {"error": "not found"})

    def _handle_ask(self, body: bytes) -> Response:
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return json_response(400, {"error": "body must be JSON"})
        if not isinstance(payload, dict):
            return json_response(400, {"error": "body must be a JSON object"})
        question = str(payload.get("question") or "").strip()
        if not question:
            return json_response(400, {"error": "question is required"})
        if len(question) > MAX_QUESTION_CHARS:
            return json_response(413, {"error": f"question is longer than {MAX_QUESTION_CHARS} characters"})
        try:
            answer = self.ask_fn(question)
        except Exception as error:  # keep serving; the UI shows the reason
            self.log(f"ask failed: {error}")
            return json_response(502, {"error": f"the assistant call failed: {str(error)[:200]}"})
        return json_response(200, answer.to_dict())


def make_handler(app: ChatApp):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # drop idle/speculative sockets instead of blocking the accept loop

        def _respond(self, response: Response) -> None:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(response.body)

        def do_GET(self) -> None:  # noqa: N802 - stdlib naming
            self._respond(app.handle("GET", self.path))

        def do_POST(self) -> None:  # noqa: N802 - stdlib naming
            length = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(length) if length > 0 else b""
            self._respond(app.handle("POST", self.path, body))

        def log_message(self, fmt: str, *args) -> None:  # quiet access logs
            pass

    return Handler


def serve(app: ChatApp, host: str = "127.0.0.1", port: int = 8765) -> None:
    """Single-threaded on purpose: one local user, one question at a time (the free
    tier is rate-limited anyway), and no worker threads to reason about. Idle
    sockets are dropped by Handler.timeout instead of blocking the accept loop."""
    server = HTTPServer((host, port), make_handler(app))
    app.log(f"serving on http://{host}:{port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
