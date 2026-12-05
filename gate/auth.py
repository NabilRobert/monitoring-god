"""The login: a new random username and password every day, sent to the
Telegram chat; a session cookie until the next change (ADR-014). One login
opens every site behind the gate.

Both are random (about 40 and 79 bits), so a salted HMAC-SHA256 is enough to
keep them out of the database in plain text: slow hashing protects guessable
passwords, and nobody picks these."""

import hmac
import html
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Protocol

from gate import transcript
from gate.config import Settings
from gate.store import NewLogin, Store
from gate.telegram import Telegram, TelegramError
from gate.transcript import NoTranscript, Transcript

log = logging.getLogger("gate")

# No 0/o, 1/l/i: easy to read off a phone.
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
FAILS_PER_IP = 5
FAIL_WINDOW_S = 15 * 60
RETRY_AFTER_FAILED_SEND_S = 120


def _random(n: int) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(n))


def new_login() -> tuple[str, str]:
    password = "-".join(_random(4) for _ in range(4))
    return _random(8), password


def digest(salt: str, value: str) -> str:
    return hmac.new(salt.encode(), value.encode(), sha256).hexdigest()


def next_rotation(now: float, settings: Settings) -> float:
    local = datetime.fromtimestamp(now, settings.tz)
    at = local.replace(
        hour=settings.rotate_hour, minute=settings.rotate_minute, second=0, microsecond=0
    )
    if at <= local:
        at += timedelta(days=1)
    return at.timestamp()


class Delivery(Protocol):
    def send_login(self, username: str, password: str, valid_until: float) -> int | None: ...
    def retract(self, message_id: int) -> None: ...
    def signed_in(self, ip: str, site: str) -> None: ...


FERN = "— Fern 🌸"


class TelegramDelivery:
    def __init__(self, telegram: Telegram, settings: Settings) -> None:
        self._tg = telegram
        self._s = settings

    def send_login(self, username: str, password: str, valid_until: float) -> int | None:
        # "Dec 5 07:00 WIB"
        until = datetime.fromtimestamp(valid_until, self._s.tz).strftime("%b %-d %H:%M %Z")

        # Fern, the monitoring's name, speaks as in the alerts
        # (deploy/alertmanager/templates/telegram.tmpl); the facts stay plain.
        def text(user: str, secret: str) -> str:
            return "\n".join(
                [
                    f"🔑 <b>Today's login</b> · {html.escape(self._s.host_label)}",
                    "<i>Here's today's key. Keep it to yourself, okay?</i>",
                    "",
                    f"<blockquote>Username: <code>{user}</code>",
                    f"Password: <code>{secret}</code></blockquote>",
                    *([f"🔗 {html.escape(self._s.link)}"] if self._s.link else []),
                    f"⏳ Until {until}. Earlier logins and sessions no longer work.",
                    FERN,
                ]
            )

        # The dashboard's copy of the chat never holds the login (ADR-017).
        hidden = "<i>only in Telegram</i>"
        message_id = self._tg.send(text(username, password), shown=text(hidden, hidden))
        # Pinned, so today's login is one tap away; retract() deletes it,
        # and its pin, when the next one comes.
        try:
            self._tg.pin(message_id)
        except TelegramError as e:
            log.warning("could not pin the login message: %s", e)
        return message_id

    def retract(self, message_id: int) -> None:
        self._tg.delete(message_id)

    def signed_in(self, ip: str, site: str) -> None:
        lines = [
            f"🔓 <b>Gate sign-in</b> · {html.escape(self._s.host_label)}",
            f"📍 {html.escape(site)} from {html.escape(ip)}",
            "<i>Welcome back~</i>",
            "",
            "<blockquote>Not you? A new login signs everyone out:",
            "<code>docker compose exec gate python -m gate rotate</code></blockquote>",
            FERN,
        ]
        self._tg.send("\n".join(lines))


class LogDelivery:
    """For a preview or the tests: the login goes to the container's log."""

    def __init__(self, sink: Callable[[str], None] = print) -> None:
        self._sink = sink

    def send_login(self, username: str, password: str, valid_until: float) -> int | None:
        self._sink(f"gate login: username {username} password {password}")
        return None

    def retract(self, message_id: int) -> None:
        pass

    def signed_in(self, ip: str, site: str) -> None:
        self._sink(f"gate sign-in to {site} from {ip}")


class Auth:
    def __init__(
        self,
        store: Store,
        delivery: Delivery,
        settings: Settings,
        notes: Transcript | None = None,
    ) -> None:
        self._store = store
        self._delivery = delivery
        self._settings = settings
        # Failed sign-ins, for the dashboard's copy of the chat (ADR-017).
        self._notes = notes or NoTranscript()
        self._fails: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._retry_at = 0.0

    def tick(self, now: float | None = None, *, force: bool = False) -> bool:
        """Rotate the login if it's due. Returns whether it rotated.

        The new login only replaces the old one once Telegram has taken the
        message: if sending fails, the old one keeps working and this tries
        again in two minutes, so a Telegram outage never locks Arthur out."""
        now = time.time() if now is None else now
        with self._lock:
            current = self._store.active_credentials()
            due = current is None or now >= current.rotate_after
            if not (force or (due and now >= self._retry_at)):
                return False
            username, password = new_login()
            valid_until = next_rotation(now, self._settings)
            try:
                message_id = self._delivery.send_login(username, password, valid_until)
            except TelegramError as e:
                self._retry_at = now + RETRY_AFTER_FAILED_SEND_S
                log.error("could not send the new login, the old one stays: %s", e)
                return False
            salt = secrets.token_hex(16)
            self._store.activate_credentials(
                NewLogin(
                    user_digest=digest(salt, username),
                    pass_digest=digest(salt, password),
                    salt=salt,
                    created_at=now,
                    rotate_after=valid_until,
                    message_id=message_id,
                )
            )
            log.info(
                "login rotated, valid until %s",
                datetime.fromtimestamp(valid_until, self._settings.tz).isoformat(
                    timespec="minutes"
                ),
            )
        if current and current.message_id:
            try:
                self._delivery.retract(current.message_id)
            except TelegramError as e:
                log.warning("could not delete the previous login message: %s", e)
        return True

    def last_rotated(self) -> float | None:
        """When the login in use was made, or None before the first."""
        current = self._store.active_credentials()
        return current.created_at if current else None

    def rate_limited(self, ip: str, now: float) -> bool:
        fails = self._fails[ip]
        while fails and fails[0] < now - FAIL_WINDOW_S:
            fails.popleft()
        return len(fails) >= FAILS_PER_IP

    def sign_in(
        self, username: str, password: str, ip: str, site: str = "", now: float | None = None
    ) -> str:
        """Returns a session token, or "" for a wrong login. Raises RateLimited."""
        now = time.time() if now is None else now
        with self._lock:
            if self.rate_limited(ip, now):
                raise RateLimited
            cred = self._store.active_credentials()
            ok = cred is not None and all(
                [  # both compared, always: no early exit to time
                    hmac.compare_digest(digest(cred.salt, username.strip()), cred.user_digest),
                    hmac.compare_digest(digest(cred.salt, password.strip()), cred.pass_digest),
                ]
            )
            if not ok or cred is None:
                self._fails[ip].append(now)
                log.warning("failed login to %s from %s", site, ip)
                locked = " · locked out for 15 min" if self.rate_limited(ip, now) else ""
                self._notes.record(
                    transcript.note(
                        f"Failed sign-in to {site or 'the gate'} from {ip}{locked}", "warning"
                    )
                )
                return ""
            self._fails.pop(ip, None)
            token = secrets.token_urlsafe(32)
            self._store.add_session(digest("session", token), cred.id, now)
        log.info("sign-in to %s from %s", site, ip)
        try:
            self._delivery.signed_in(ip, site)
        except TelegramError as e:
            log.warning("could not send the sign-in note: %s", e)
        return token

    def session_ok(self, token: str, now: float | None = None) -> bool:
        if not token:
            return False
        now = time.time() if now is None else now
        return self._store.session_valid(digest("session", token), now)

    def sign_out(self, token: str) -> None:
        if token:
            self._store.remove_session(digest("session", token))


class RateLimited(Exception):
    pass
