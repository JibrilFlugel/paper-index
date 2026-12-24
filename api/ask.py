"""Vercel Python function: POST /api/ask, the same ChatApp as the local server.

Environment (Vercel project settings, or .env locally):
    GEMINI_API_KEY     required
    FILE_SEARCH_STORE  fileSearchStores/... to answer from; defaults to state/index.json
    GEMINI_MODEL       optional model override

Vercel maps api/ask.py to /api/ask. GET /api/ask is a health check that reports
which model and store the function resolved, so a misconfigured deploy is visible
without spending a generation.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

from kb import chat  # noqa: E402
from kb.config import load_settings  # noqa: E402
from kb.state import State  # noqa: E402
from kb.web import ChatApp, Response, json_response  # noqa: E402

ATTEMPT_TIMEOUT_MS = 90_000
RATE_LIMIT = 10  # questions per window per client address (per warm instance)
RATE_WINDOW_S = 60.0

_app: ChatApp | None = None
_meta: dict[str, str] = {}
_rate_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def store_name_from(settings, env=os.environ) -> str:
    """FILE_SEARCH_STORE wins; otherwise the store recorded in state/index.json."""
    explicit = (env.get("FILE_SEARCH_STORE") or "").strip()
    if explicit:
        return explicit
    name = State.load(settings.state_path).store_name
    if not name:
        raise RuntimeError("set FILE_SEARCH_STORE or ship a state/index.json with a store_name")
    return name


def make_app() -> ChatApp:
    settings = load_settings()
    store_name = store_name_from(settings)
    client = genai.Client(api_key=settings.api_key,
                          http_options=types.HttpOptions(timeout=ATTEMPT_TIMEOUT_MS))
    app = ChatApp(lambda question: chat.ask(client, settings.model, store_name, question,
                                            fallback_model=settings.fallback_model, log=print),
                  log=print)
    _meta.update(model=settings.model, store=store_name)
    return app


def get_app() -> ChatApp:
    """Build on first request so a missing env var is a 500, not a broken build."""
    global _app
    if _app is None:
        _app = make_app()
    return _app


def rate_limited(client_ip: str, now: float | None = None) -> bool:
    """Sliding-window limiter; best effort on serverless (per warm instance)."""
    now = time.monotonic() if now is None else now
    with _rate_lock:
        window = _hits[client_ip]
        while window and now - window[0] > RATE_WINDOW_S:
            window.popleft()
        if len(window) >= RATE_LIMIT:
            return True
        window.append(now)
        return False


class handler(BaseHTTPRequestHandler):
    def _respond(self, response: Response) -> None:
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(response.body)

    def _client_ip(self) -> str:
        forwarded = self.headers.get("x-forwarded-for", "")
        return forwarded.split(",")[0].strip() or self.headers.get("x-real-ip", "unknown")

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        if self.path.split("?", 1)[0] != "/api/ask":
            self._respond(json_response(404, {"error": "not found"}))
            return
        try:
            get_app()
        except Exception as error:
            self._respond(json_response(500, {"ok": False, "error": f"not configured: {str(error)[:200]}"}))
            return
        self._respond(json_response(200, {"ok": True, **_meta}))

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        if self.path.split("?", 1)[0] != "/api/ask":
            self._respond(json_response(404, {"error": "not found"}))
            return
        if rate_limited(self._client_ip()):
            self._respond(json_response(429, {"error": "too many questions from this address; try again in a minute"}))
            return
        try:
            app = get_app()
        except Exception as error:
            self._respond(json_response(500, {"ok": False, "error": f"not configured: {str(error)[:200]}"}))
            return
        self._respond(app.handle("POST", self.path, body))

    def log_message(self, fmt: str, *args) -> None:  # quiet access logs
        pass
