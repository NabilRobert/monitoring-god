"""The gate's HTTP side, standard library only (ADR-014). Every path is under
/_gate/, so a gated site's Caddy block can hand that prefix to the gate and
everything else to the site (docs/runbook-dashboard.md has the snippet):

- GET /_gate/verify: Caddy's forward_auth asks this before each request.
  200 lets it through; otherwise the answer goes back to the visitor: a
  redirect to the login page for a page, 401 for anything else.
- GET and POST /_gate/login, POST /_gate/logout: the login page.
"""

import html
import logging
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any, ClassVar

from gate.auth import Auth, RateLimited
from gate.config import Settings

log = logging.getLogger("gate")

STATIC = resources.files("gate") / "static"
STATIC_FILES = {
    "/_gate/static/gate.css": "text/css; charset=utf-8",
    "/_gate/static/icon.svg": "image/svg+xml",
}
MAX_FORM_BODY = 4096
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
        "frame-ancestors 'none'; base-uri 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    # same-origin, not no-referrer: under no-referrer a browser sends
    # "Origin: null" with its form posts, and the gate refuses those.
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}
MESSAGES = {
    "bad": "That username and password don't match today's login.",
    "rate": "Too many tries from your address. Wait 15 minutes, then try again.",
    "out": "Signed out.",
}


def safe_return_path(raw: str) -> str:
    """Where to go after signing in: a path on the same site, never another site."""
    if (
        not raw.startswith("/")
        or raw.startswith(("//", "/_gate/"))
        or any(c in raw for c in "\r\n\\")
        or len(raw) > 2000
    ):
        return "/"
    return raw


class GateHandler(BaseHTTPRequestHandler):
    auth: ClassVar[Auth]
    settings: ClassVar[Settings]
    server_version = "gate"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        pass  # sign-ins and failures are logged where they happen

    def _send(
        self,
        code: int,
        body: bytes = b"",
        ctype: str = "text/plain",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in {**SECURITY_HEADERS, **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _redirect(self, to: str, cookie: str = "") -> None:
        headers = {"Location": to}
        if cookie:
            headers["Set-Cookie"] = cookie
        self._send(HTTPStatus.SEE_OTHER, headers=headers)

    @property
    def cookie_name(self) -> str:
        return "__Secure-gate" if self.settings.cookie_secure else "gate"

    def _cookie(self, value: str, max_age: int) -> str:
        parts = [
            f"{self.cookie_name}={value}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={max_age}",
        ]
        if self.settings.cookie_domain:
            parts.append(f"Domain={self.settings.cookie_domain}")
        if self.settings.cookie_secure:
            parts.append("Secure")
        return "; ".join(parts)

    def _token(self) -> str:
        morsel = SimpleCookie(self.headers.get("Cookie", "")).get(self.cookie_name)
        return morsel.value if morsel else ""

    def _client_ip(self) -> str:
        header = self.settings.client_ip_header
        forwarded = self.headers.get(header, "").strip() if header else ""
        return forwarded[:64] or self.client_address[0]

    def _site(self) -> str:
        return self.headers.get("X-Forwarded-Host") or self.headers.get("Host", "")

    # Routes

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path == "/healthz":
            return self._send(200, b"ok\n")
        if url.path == "/_gate/verify":
            return self._verify()
        if url.path in STATIC_FILES:
            body = (STATIC / url.path.removeprefix("/_gate/static/")).read_bytes()
            return self._send(
                200, body, STATIC_FILES[url.path], {"Cache-Control": "public, max-age=3600"}
            )
        if url.path == "/_gate/login":
            return self._login_page(query.get("e", [""])[0], query.get("rd", ["/"])[0])
        self._send(404, b"not found\n")

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        if origin is not None and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"):
            return self._send(403, b"cross-origin request refused\n")
        path = urllib.parse.urlsplit(self.path).path
        if path == "/_gate/login":
            return self._sign_in()
        if path == "/_gate/logout":
            self.auth.sign_out(self._token())
            return self._redirect("/_gate/login?e=out", self._cookie("", 0))
        self._send(404, b"not found\n")

    def _verify(self) -> None:
        if self.auth.session_ok(self._token()):
            return self._send(200)
        uri = self.headers.get("X-Forwarded-Uri", "")
        wants_page = self.headers.get(
            "X-Forwarded-Method", "GET"
        ) == "GET" and "text/html" in self.headers.get("Accept", "")
        if uri and wants_page:
            rd = urllib.parse.quote(safe_return_path(uri), safe="")
            return self._redirect(f"/_gate/login?rd={rd}")
        self._send(401, b'{"error": "signed out"}', "application/json")

    def _login_page(self, message: str, rd: str) -> None:
        page = (STATIC / "login.html").read_text()
        text = MESSAGES.get(message, "")
        role = "status" if message == "out" else "alert"
        note = f'<p class="msg msg-{message}" role="{role}">{text}</p>' if text else ""
        page = (
            page.replace("<!--message-->", note)
            .replace("{{site}}", html.escape(self._site()))
            .replace("{{rd}}", html.escape(safe_return_path(rd), quote=True))
        )
        self._send(200, page.encode(), "text/html; charset=utf-8")

    def _sign_in(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_FORM_BODY:
            return self._send(413, b"too large\n")
        form = urllib.parse.parse_qs(self.rfile.read(length).decode(errors="replace"))
        username = form.get("username", [""])[0][:64]
        password = form.get("password", [""])[0][:64]
        rd = safe_return_path(form.get("rd", ["/"])[0])
        back = urllib.parse.quote(rd, safe="")
        try:
            token = self.auth.sign_in(username, password, self._client_ip(), self._site())
        except RateLimited:
            return self._redirect(f"/_gate/login?e=rate&rd={back}")
        if not token:
            return self._redirect(f"/_gate/login?e=bad&rd={back}")
        self._redirect(rd, self._cookie(token, 26 * 3600))


def serve(auth: Auth, settings: Settings) -> None:
    GateHandler.auth = auth
    GateHandler.settings = settings
    server = ThreadingHTTPServer(("0.0.0.0", settings.port), GateHandler)
    server.daemon_threads = True
    threading.Thread(target=_rotate_forever, args=(auth,), daemon=True).start()
    log.info("listening on :%d", settings.port)
    server.serve_forever()


def _rotate_forever(auth: Auth) -> None:
    while True:
        try:
            auth.tick()
        except Exception:
            log.exception("login rotation failed")
        time.sleep(30)
