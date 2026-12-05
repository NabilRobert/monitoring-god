"""Two listeners, standard library only (ADR-014):

- the page and its API (DASHBOARD_UI_PORT), reached through Caddy and the
  gate, and checked with the gate again here;
- Alertmanager's webhook (DASHBOARD_HOOK_PORT), never published: only the
  containers of this stack reach it.
"""

import json
import logging
import math
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, ClassVar

from dashboard import chat, feed, state, traffic
from dashboard.config import Settings
from dashboard.sources import VictoriaMetrics
from dashboard.store import Store

log = logging.getLogger("dashboard")

# The Vue app, built by Vite into static/ (web/vite.config.ts; the Dockerfile builds it).
STATIC = resources.files("dashboard") / "static"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    # The self-hosted font (web/src/main.ts).
    ".woff2": "font/woff2",
}
MAX_HOOK_BODY = 1 << 20
STATE_CACHE_S = 20
# Traffic counts move by the minute; each range is cached on its own.
TRAFFIC_CACHE_S = 60
# Fern's /logins: who has been on the server (deploy/vector/security.yaml).
LOGIN_ALERTS = ("SSHLogin", "SudoCommand", "SudoAuthFailure")
LOGINS_RANGES = {"24h": 86400.0, "7d": 7 * 86400.0}
GATE_CACHE_S = 30
PAGE_SIZE = 50
RANGES = {"24h": 1, "7d": 7, "30d": 30}
# The chat stream (ADR-017): a page of the newest, and at most this many changes per look.
CHAT_PAGE = 60
CHAT_CHANGES_MAX = 500
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
        "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    # same-origin, not no-referrer: under no-referrer a browser sends
    # "Origin: null" with its form posts, and the gate refuses those.
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class GateCheck:
    """Asks the gate whether a request's cookies hold a live session, with a
    short cache so a page load doesn't ask once per file."""

    def __init__(self, verify_url: str) -> None:
        self._url = verify_url
        self._ok: dict[str, float] = {}
        self._lock = threading.Lock()

    def allows(self, cookie_header: str) -> bool:
        if not self._url:
            return True
        if not cookie_header:
            return False
        now = time.time()
        with self._lock:
            if self._ok.get(cookie_header, 0) > now:
                return True
        req = urllib.request.Request(self._url, headers={"Cookie": cookie_header})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                ok = resp.status == 200
        except Exception:  # noqa: BLE001 - 401, or the gate is down: no entry
            ok = False
        if ok:
            with self._lock:
                self._ok = {k: v for k, v in self._ok.items() if v > now}
                self._ok[cookie_header] = now + GATE_CACHE_S
        return ok


class App:
    """What the handlers share."""

    def __init__(self, settings: Settings, store: Store) -> None:
        self.settings = settings
        self.store = store
        self.files = static_files()
        self.vm = VictoriaMetrics(settings.vm_url)
        self.gate = GateCheck(settings.gate_verify_url)
        self._state: tuple[float, bytes] = (0.0, b"")
        self._state_lock = threading.Lock()
        self._traffic: dict[str, tuple[float, bytes]] = {}
        self._traffic_lock = threading.Lock()

    def state_json(self) -> bytes:
        with self._state_lock:
            at, body = self._state
            if time.time() - at > STATE_CACHE_S or not body:
                body = json.dumps(state.build(self.settings, self.vm)).encode()
                self._state = (time.time(), body)
            return body

    def traffic_json(self, range_name: str) -> bytes:
        range_name = range_name if range_name in traffic.RANGES else "7d"
        with self._traffic_lock:
            at, body = self._traffic.get(range_name, (0.0, b""))
            if time.time() - at > TRAFFIC_CACHE_S or not body:
                now = time.time()
                body = json.dumps(traffic.build_or_error(self.vm, range_name, now)).encode()
                self._traffic[range_name] = (now, body)
            return body

    def site_traffic_json(self, site: str) -> bytes:
        summary = json.loads(self.traffic_json("24h"))
        return json.dumps(traffic.site_detail_or_error(self.vm, summary, site)).encode()

    def logins_json(self, range_name: str, now: float | None = None) -> bytes:
        now = time.time() if now is None else now
        window = LOGINS_RANGES.get(range_name, LOGINS_RANGES["24h"])
        items = self.store.firing(since=now - window, alertnames=LOGIN_ALERTS)
        return json.dumps({"items": items}).encode()

    def feed_json(self, params: dict[str, str], now: float | None = None) -> bytes:
        now = time.time() if now is None else now
        days = RANGES.get(params.get("range", ""), 7)
        kind = params.get("kind", "")
        kind = kind if kind in ("page", "ticket", "resolved") else ""
        query = params.get("q", "")[:100]
        before = int(params["before"]) if params.get("before", "").isdigit() else 0
        since, bucket_s = feed_window(days, now)
        items = self.store.feed(
            since=since, kind=kind, query=query, before_id=before, limit=PAGE_SIZE
        )
        body: dict[str, Any] = {
            "items": items,
            "next": items[-1]["id"] if len(items) == PAGE_SIZE else None,
        }
        if not before:
            body["buckets"] = self.store.feed_buckets(
                since=since, bucket_s=bucket_s, kind=kind, query=query
            )
            body["since"], body["bucket_s"] = since, bucket_s
            body["n_buckets"] = 24 if days == 1 else days
        return json.dumps(body).encode()

    def chat_json(self, params: dict[str, str], now: float | None = None) -> bytes:
        """The chat and the alerts as one stream, newest first: a page before
        `before` (the newest without it), or, given `seq` and `alert`, what
        changed since. The cursors for the next look come with either."""
        seq, alert = params.get("seq", ""), params.get("alert", "")
        if seq.isdigit() and alert.isdigit():
            items = self.store.chat_since(int(seq), int(alert), CHAT_CHANGES_MAX)
            older = None
        else:
            before = _number(params.get("before", "")) or (time.time() if now is None else now) + 1
            merged = sorted(
                self.store.chat_before(before, CHAT_PAGE), key=lambda i: i["at"], reverse=True
            )
            items = merged[:CHAT_PAGE]
            full = len(merged) > CHAT_PAGE or len(items) == CHAT_PAGE
            older = items[-1]["at"] if full else None
        next_seq, next_alert = self.store.chat_cursors()
        return json.dumps(
            {"items": items, "older": older, "seq": next_seq, "alert": next_alert}
        ).encode()


def _number(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) and value > 0 else None


# The Telegram messages show times in WIB (alertmanager/templates/), so the
# feed's days are WIB days too.
WIB = timezone(timedelta(hours=7))


def static_files() -> dict[str, tuple[bytes, str, str]]:
    """Every file of the build, read once: URL path -> (body, type, cache).
    Only these paths are served, so no request can reach another file."""
    files: dict[str, tuple[bytes, str, str]] = {}

    def walk(node: Traversable, prefix: str) -> None:
        for child in node.iterdir():
            path = f"{prefix}/{child.name}"
            if child.is_dir():
                walk(child, path)
            elif (ctype := CONTENT_TYPES.get(Path(child.name).suffix)) is not None:
                # Vite names assets by their content hash: they never change.
                cache = "public, max-age=31536000, immutable" if prefix == "/assets" else "no-store"
                files[path] = (child.read_bytes(), ctype, cache)

    if STATIC.is_dir():
        walk(STATIC, "")
    if "/index.html" in files:
        files["/"] = files["/index.html"]
    return files


def feed_window(days: int, now: float) -> tuple[float, int]:
    """Where the feed's range starts, and its bar width: hours for a day,
    otherwise calendar days in WIB."""
    local = datetime.fromtimestamp(now, WIB)
    if days == 1:
        start = local.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
        return start.timestamp(), 3600
    start = local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    return start.timestamp(), 86400


class Handler(BaseHTTPRequestHandler):
    app: ClassVar[App]
    server_version = "dashboard"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(
        self,
        code: int,
        body: bytes,
        ctype: str = "text/plain",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in {"Cache-Control": "no-store", **SECURITY_HEADERS, **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


class UIHandler(Handler):
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/healthz":
            return self._send(200, b"ok\n")
        if not self.app.gate.allows(self.headers.get("Cookie", "")):
            return self._send(401, b'{"error": "signed out"}', "application/json")
        if url.path in self.app.files:
            body, ctype, cache = self.app.files[url.path]
            return self._send(200, body, ctype, {"Cache-Control": cache})
        params = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        api: dict[str, Callable[[], bytes]] = {
            "/api/state": self.app.state_json,
            "/api/traffic": lambda: self.app.traffic_json(params.get("range", "")),
            "/api/feed": lambda: self.app.feed_json(params),
            "/api/chat": lambda: self.app.chat_json(params),
        }
        if url.path in api:
            return self._send(200, api[url.path](), "application/json")
        self._send(404, b"not found\n")


class HookHandler(Handler):
    """The unpublished port: Alertmanager posts here, Fern (gate/bot.py)
    reads the state, feed, traffic and logins here, and the gate posts its
    copy of the chat here (/chat, ADR-017), all without the gate's cookie. No Caddy block routes to it: only this stack's containers reach
    it, and the front Caddy, which shares monitor_front and already sees
    every signed-in page (ADR-016)."""

    def do_GET(self) -> None:
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/state":
            return self._send(200, self.app.state_json(), "application/json")
        params = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        if url.path == "/feed":
            # The last 30 days, newest first; `before` pages back (/feed in Telegram).
            body = self.app.feed_json({"range": "30d", "before": params.get("before", "")})
        elif url.path == "/traffic":
            # The last 24 h for every site, or one site's detail (/traffic in Telegram).
            site = params.get("site", "")
            body = self.app.site_traffic_json(site) if site else self.app.traffic_json("24h")
        elif url.path == "/logins":
            body = self.app.logins_json(params.get("range", "24h"))
        else:
            return self._send(404, b"not found\n")
        self._send(200, body, "application/json")

    def do_POST(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path not in ("/alertmanager", "/chat"):
            return self._send(404, b"not found\n")
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_HOOK_BODY:
            return self._send(413, b"too large\n")
        if path == "/chat":
            return self._chat(length)
        try:
            notification = feed.parse(json.loads(self.rfile.read(length)))
        except (ValueError, feed.BadPayload) as e:
            log.warning("refused a webhook call: %s", e)
            return self._send(400, b"bad payload\n")
        self.app.store.add_notification(notification)
        self._send(200, b"ok\n")

    def _chat(self, length: int) -> None:
        try:
            events = chat.parse(json.loads(self.rfile.read(length)))
        except (ValueError, chat.BadEvent) as e:
            log.warning("refused a chat post: %s", e)
            return self._send(400, b"bad events\n")
        self.app.store.add_chat(events)
        self._send(200, b"ok\n")


def serve(app: App) -> None:
    Handler.app = app
    ui = ThreadingHTTPServer(("0.0.0.0", app.settings.ui_port), UIHandler)
    hook = ThreadingHTTPServer(("0.0.0.0", app.settings.hook_port), HookHandler)
    ui.daemon_threads = hook.daemon_threads = True
    threading.Thread(target=hook.serve_forever, daemon=True).start()
    log.info(
        "listening on :%d (page) and :%d (webhook)", app.settings.ui_port, app.settings.hook_port
    )
    ui.serve_forever()
