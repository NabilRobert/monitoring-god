"""The gate: the daily login, its delivery, sessions, and the HTTP contract
Caddy's forward_auth relies on. No Docker: a real server on a free port."""

import http.client
import re
import threading
import urllib.parse
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from gate import config
from gate.auth import (
    FAILS_PER_IP,
    Auth,
    LogDelivery,
    RateLimited,
    TelegramDelivery,
    next_rotation,
)
from gate.config import Settings
from gate.server import GateHandler, safe_return_path
from gate.store import Store
from gate.telegram import Buttons, Telegram, TelegramError

WIB = timezone(timedelta(hours=7))
# 2026-12-04 10:00 WIB: three hours after the 07:00 rotation.
T0 = datetime(2026, 12, 4, 10, 0, tzinfo=WIB).timestamp()
DAY = 86400.0


def settings(tmp_path: Path) -> Settings:
    return Settings(
        host_label="test-host",
        rotate_hour=7,
        rotate_minute=0,
        tz=WIB,
        deliver="log",
        telegram_api_url="http://telegram.invalid",
        secrets_dir=tmp_path,
        db_path=tmp_path / "gate.db",
        cookie_domain="example.org",
        cookie_secure=True,
        link="https://monitor.example.org",
        client_ip_header="X-Gate-Client-IP",
        port=0,
        chat_log_url="",
    )


class Recorder:
    """A delivery that keeps what it sent, and can be told to fail."""

    def __init__(self) -> None:
        self.logins: list[tuple[str, str]] = []
        self.retracted: list[int] = []
        self.sign_ins: list[tuple[str, str]] = []
        self.failing = False

    def send_login(self, username: str, password: str, valid_until: float) -> int | None:
        if self.failing:
            raise TelegramError("sendMessage failed: URLError")
        self.logins.append((username, password))
        return len(self.logins)

    def retract(self, message_id: int) -> None:
        self.retracted.append(message_id)

    def signed_in(self, ip: str, site: str) -> None:
        self.sign_ins.append((ip, site))


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def auth(tmp_path: Path, recorder: Recorder) -> Auth:
    a = Auth(Store(tmp_path / "gate.db"), recorder, settings(tmp_path))
    assert a.tick(T0)
    return a


# Rotation


def test_the_first_tick_sends_a_login_that_signs_in(auth: Auth, recorder: Recorder) -> None:
    username, password = recorder.logins[0]
    assert re.fullmatch(r"[a-z2-9]{8}", username)
    assert re.fullmatch(r"([a-z2-9]{4}-){3}[a-z2-9]{4}", password)
    token = auth.sign_in(username, password, "192.0.2.1", "monitor.example.org", now=T0)
    assert token and auth.session_ok(token, now=T0)
    assert recorder.sign_ins == [("192.0.2.1", "monitor.example.org")]


def test_the_login_lasts_until_the_next_morning(auth: Auth, recorder: Recorder) -> None:
    assert not auth.tick(T0 + 20 * 3600)  # 06:00 the next day
    assert auth.tick(T0 + 21 * 3600)  # 07:00
    assert len(recorder.logins) == 2


def test_rotation_ends_the_old_login_and_every_session(auth: Auth, recorder: Recorder) -> None:
    old_user, old_pass = recorder.logins[0]
    token = auth.sign_in(old_user, old_pass, "192.0.2.1", now=T0)
    auth.tick(T0 + DAY)
    assert not auth.session_ok(token, now=T0 + DAY)
    assert auth.sign_in(old_user, old_pass, "192.0.2.1", now=T0 + DAY) == ""
    assert auth.sign_in(*recorder.logins[1], "192.0.2.1", now=T0 + DAY)


def test_rotation_deletes_the_previous_telegram_message(auth: Auth, recorder: Recorder) -> None:
    auth.tick(T0 + DAY)
    assert recorder.retracted == [1]


def test_a_failed_send_keeps_the_old_login_and_retries(auth: Auth, recorder: Recorder) -> None:
    recorder.failing = True
    assert not auth.tick(T0 + DAY)
    # Still the old login: a Telegram outage never locks anyone out.
    assert auth.sign_in(*recorder.logins[0], "192.0.2.1", now=T0 + DAY)
    recorder.failing = False
    assert not auth.tick(T0 + DAY + 60)  # waits two minutes between tries
    assert auth.tick(T0 + DAY + 121)
    assert len(recorder.logins) == 2


def test_force_rotates_before_it_is_due(auth: Auth, recorder: Recorder) -> None:
    assert auth.tick(T0 + 60, force=True)
    assert len(recorder.logins) == 2


def test_the_store_keeps_digests_not_the_login(
    tmp_path: Path, auth: Auth, recorder: Recorder
) -> None:
    raw = (tmp_path / "gate.db").read_bytes()
    for secret in recorder.logins[0]:
        assert secret.encode() not in raw


def test_next_rotation_is_the_next_seven_oclock(tmp_path: Path) -> None:
    s = settings(tmp_path)
    before = datetime(2026, 12, 4, 6, 59, tzinfo=WIB).timestamp()
    at = datetime(2026, 12, 4, 7, 0, tzinfo=WIB).timestamp()
    assert next_rotation(before, s) == at
    assert next_rotation(at, s) == at + DAY
    assert datetime.fromtimestamp(next_rotation(T0, s), UTC).hour == 0  # 07:00 WIB


def test_log_delivery_prints_the_login() -> None:
    lines: list[str] = []
    LogDelivery(lines.append).send_login("user", "pass", 0)
    assert lines == ["gate login: username user password pass"]


class SentMessages(Telegram):
    """Telegram without the network: keeps each message it is asked to send."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__("http://telegram.invalid", tmp_path)
        self.sent: list[str] = []
        self.shown: list[str] = []

        self.pinned: list[int] = []

    def send(
        self,
        html: str,
        *,
        silent: bool = True,
        buttons: Buttons | None = None,
        shown: str | None = None,
    ) -> int:
        self.sent.append(html)
        self.shown.append(html if shown is None else shown)
        return len(self.sent)

    def pin(self, message_id: int) -> None:
        self.pinned.append(message_id)


def test_the_login_message_links_to_the_page_and_is_signed(tmp_path: Path) -> None:
    tg = SentMessages(tmp_path)
    TelegramDelivery(tg, settings(tmp_path)).send_login("user", "pass", T0)
    assert "<code>user</code>" in tg.sent[0] and "<code>pass</code>" in tg.sent[0]
    assert "https://monitor.example.org" in tg.sent[0]
    assert tg.sent[0].endswith("— Fern 🌸")


def test_the_dashboard_s_copy_of_the_login_message_hides_the_login(tmp_path: Path) -> None:
    tg = SentMessages(tmp_path)
    TelegramDelivery(tg, settings(tmp_path)).send_login("user4567", "abcd-efgh", T0)
    assert "user4567" not in tg.shown[0] and "abcd-efgh" not in tg.shown[0]
    assert "<code><i>only in Telegram</i></code>" in tg.shown[0]
    assert tg.shown[0].replace("<i>only in Telegram</i>", "x") == tg.sent[0].replace(
        "user4567", "x"
    ).replace("abcd-efgh", "x")


def test_the_login_message_says_until_when_in_wib(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GATE_UTC_OFFSET_HOURS", raising=False)
    tg = SentMessages(tmp_path)
    wib = replace(settings(tmp_path), tz=config.load().tz)
    TelegramDelivery(tg, wib).send_login("user", "pass", T0)
    assert "Until Dec 4 10:00 WIB" in tg.sent[0]


def test_each_login_message_is_pinned_and_only_the_login(tmp_path: Path) -> None:
    tg = SentMessages(tmp_path)
    delivery = TelegramDelivery(tg, settings(tmp_path))
    assert delivery.send_login("user", "pass", T0) == 1
    delivery.signed_in("203.0.113.7", "site")
    assert tg.pinned == [1]


def test_a_login_that_cannot_be_pinned_still_counts(tmp_path: Path) -> None:
    class NoPins(SentMessages):
        def pin(self, message_id: int) -> None:
            raise TelegramError("pinChatMessage was refused")

    assert TelegramDelivery(NoPins(tmp_path), settings(tmp_path)).send_login("u", "p", T0) == 1


def test_the_sign_in_note_says_how_to_lock_others_out(tmp_path: Path) -> None:
    tg = SentMessages(tmp_path)
    TelegramDelivery(tg, settings(tmp_path)).signed_in("203.0.113.7", "<b>site</b>")
    assert "&lt;b&gt;site&lt;/b&gt; from 203.0.113.7" in tg.sent[0]
    assert "python -m gate rotate" in tg.sent[0]
    assert tg.sent[0].endswith("— Fern 🌸")


# Signing in


def test_a_wrong_login_fails(auth: Auth, recorder: Recorder) -> None:
    username, password = recorder.logins[0]
    assert auth.sign_in(username, "wrong", "192.0.2.1", now=T0) == ""
    assert auth.sign_in("wrong", password, "192.0.2.1", now=T0) == ""
    assert recorder.sign_ins == []


def test_too_many_failures_lock_out_that_address_only(auth: Auth, recorder: Recorder) -> None:
    for _ in range(FAILS_PER_IP):
        auth.sign_in("x", "y", "192.0.2.66", now=T0)
    with pytest.raises(RateLimited):
        auth.sign_in(*recorder.logins[0], "192.0.2.66", now=T0)
    assert auth.sign_in(*recorder.logins[0], "192.0.2.1", now=T0)
    # The lockout lasts 15 minutes.
    assert auth.sign_in(*recorder.logins[0], "192.0.2.66", now=T0 + 15 * 60 + 1)


def test_a_failed_sign_in_is_noted_for_the_dashboard(tmp_path: Path, recorder: Recorder) -> None:
    events: list[dict[str, object]] = []

    class Notes:
        def record(self, event: dict[str, object]) -> None:
            events.append(event)

    a = Auth(Store(tmp_path / "gate.db"), recorder, settings(tmp_path), Notes())
    a.tick(T0)
    for _ in range(FAILS_PER_IP):
        a.sign_in("x", "y", "192.0.2.66", "monitor", now=T0)
    assert a.sign_in(*recorder.logins[0], "192.0.2.1", "monitor", now=T0)
    texts = [e["text"] for e in events]
    assert texts[0] == "Failed sign-in to monitor from 192.0.2.66"
    assert texts[-1] == "Failed sign-in to monitor from 192.0.2.66 · locked out for 15 min"
    assert len(texts) == FAILS_PER_IP and {e["level"] for e in events} == {"warning"}


def test_signing_out_ends_the_session(auth: Auth, recorder: Recorder) -> None:
    token = auth.sign_in(*recorder.logins[0], "192.0.2.1", now=T0)
    auth.sign_out(token)
    assert not auth.session_ok(token, now=T0)


# Where to go after signing in


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/", "/"),
        ("/api/state?x=1", "/api/state?x=1"),
        ("//evil.example/", "/"),
        ("/\\evil.example/", "/"),
        ("https://evil.example/", "/"),
        ("/ok\r\nSet-Cookie: x", "/"),
        ("/_gate/logout", "/"),
        ("", "/"),
    ],
)
def test_the_return_path_stays_on_the_site(raw: str, expected: str) -> None:
    assert safe_return_path(raw) == expected


# HTTP, as Caddy and a browser use it


@pytest.fixture
def server(tmp_path: Path, auth: Auth) -> Iterator[tuple[str, int]]:
    GateHandler.auth = auth
    GateHandler.settings = settings(tmp_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), GateHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "127.0.0.1", srv.server_port
    srv.shutdown()


def request(
    server: tuple[str, int],
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: str = "",
) -> http.client.HTTPResponse:
    conn = http.client.HTTPConnection(*server, timeout=5)
    conn.request(method, path, body=body or None, headers=headers or {})
    resp = conn.getresponse()
    resp.read()
    return resp


def sign_in(
    server: tuple[str, int], login: tuple[str, str], rd: str = "/"
) -> http.client.HTTPResponse:
    form = urllib.parse.urlencode({"username": login[0], "password": login[1], "rd": rd})
    return request(
        server, "POST", "/_gate/login", {"Content-Type": "application/x-www-form-urlencoded"}, form
    )


def test_verify_sends_a_signed_out_page_to_the_login(server: tuple[str, int]) -> None:
    resp = request(
        server,
        "GET",
        "/_gate/verify",
        {"X-Forwarded-Uri": "/apps?x=1", "X-Forwarded-Method": "GET", "Accept": "text/html"},
    )
    assert resp.status == 303
    assert resp.getheader("Location") == "/_gate/login?rd=%2Fapps%3Fx%3D1"


def test_verify_answers_401_to_a_signed_out_api_call(server: tuple[str, int]) -> None:
    resp = request(
        server,
        "GET",
        "/_gate/verify",
        {"X-Forwarded-Uri": "/api/state", "Accept": "application/json"},
    )
    assert resp.status == 401


def test_signing_in_sets_a_cookie_for_every_site_under_the_domain(
    server: tuple[str, int], recorder: Recorder
) -> None:
    resp = sign_in(server, recorder.logins[0], rd="/apps")
    assert resp.status == 303
    assert resp.getheader("Location") == "/apps"
    cookie = resp.getheader("Set-Cookie") or ""
    assert cookie.startswith("__Secure-gate=")
    for part in ("Domain=example.org", "Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
        assert part in cookie
    token = cookie.split(";")[0]
    assert request(server, "GET", "/_gate/verify", {"Cookie": token}).status == 200


def test_a_wrong_login_goes_back_to_the_form(server: tuple[str, int]) -> None:
    resp = sign_in(server, ("nobody", "wrong"), rd="/apps")
    assert resp.status == 303
    assert resp.getheader("Location") == "/_gate/login?e=bad&rd=%2Fapps"
    assert resp.getheader("Set-Cookie") is None


def test_signing_out_clears_the_cookie(server: tuple[str, int], recorder: Recorder) -> None:
    token = (sign_in(server, recorder.logins[0]).getheader("Set-Cookie") or "").split(";")[0]
    resp = request(server, "POST", "/_gate/logout", {"Cookie": token})
    assert "Max-Age=0" in (resp.getheader("Set-Cookie") or "")
    assert request(server, "GET", "/_gate/verify", {"Cookie": token}).status == 401


def test_a_cross_site_post_is_refused(server: tuple[str, int], recorder: Recorder) -> None:
    form = urllib.parse.urlencode(
        {"username": recorder.logins[0][0], "password": recorder.logins[0][1]}
    )
    headers = {
        "Origin": "https://evil.example",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    assert request(server, "POST", "/_gate/login", headers, form).status == 403
    # What a browser sends when the page's referrer policy hides the origin.
    headers["Origin"] = "null"
    assert request(server, "POST", "/_gate/login", headers, form).status == 403


def test_the_login_page_escapes_what_it_echoes(server: tuple[str, int]) -> None:
    conn = http.client.HTTPConnection(*server, timeout=5)
    conn.request("GET", '/_gate/login?rd=/x"><script>', headers={"X-Forwarded-Host": "<b>site</b>"})
    page = conn.getresponse().read().decode()
    assert "<script>" not in page and "<b>site</b>" not in page
    assert "&lt;b&gt;site&lt;/b&gt;" in page


def test_every_answer_carries_the_security_headers(server: tuple[str, int]) -> None:
    resp = request(server, "GET", "/_gate/login")
    assert resp.getheader("X-Frame-Options") == "DENY"
    assert "frame-ancestors 'none'" in (resp.getheader("Content-Security-Policy") or "")
    assert resp.getheader("Cache-Control") == "no-store"
    # Anything stricter makes browsers post "Origin: null", which is refused.
    assert resp.getheader("Referrer-Policy") == "same-origin"
