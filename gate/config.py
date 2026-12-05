"""The gate's settings, read once from the environment (deploy/compose.yaml)."""

import os
from dataclasses import dataclass
from datetime import timedelta, timezone
from pathlib import Path


def _zone(hours: float) -> timezone:
    """The rotation's zone. UTC+7 is named WIB, as everywhere else Fern
    shows a time; any other offset keeps Python's "UTC+hh:mm" name."""
    offset = timedelta(hours=hours)
    return timezone(offset, "WIB") if hours == 7 else timezone(offset)


@dataclass(frozen=True)
class Settings:
    host_label: str
    # When the username and password change each day, in `tz`.
    rotate_hour: int
    rotate_minute: int
    tz: timezone
    # "telegram" sends the new login to the chat; "log" prints it (preview, tests).
    deliver: str
    telegram_api_url: str
    secrets_dir: Path
    db_path: Path
    # The parent domain the session cookie covers, so one sign-in opens every
    # gated site under it. Empty: the cookie stays on the site signed in to.
    cookie_domain: str
    cookie_secure: bool
    # A page to open, put under the login in the Telegram message. Optional.
    link: str
    # Set by the reverse proxy to the visitor's address; ignored when empty.
    client_ip_header: str
    port: int
    # The dashboard's copy of the chat (ADR-017), on its unpublished port.
    # Empty: no copy.
    chat_log_url: str


@dataclass(frozen=True)
class BotSettings:
    """Fern's listener (gate/bot.py), in a thread of the gate."""

    # The dashboard's state and its copy of the messages, on its unpublished
    # port (dashboard/server.py).
    state_url: str
    feed_url: str
    traffic_url: str
    logins_url: str
    # blackbox_exporter, asked to probe an app now (/check).
    blackbox_url: str
    # Alertmanager, for /silence, /silences and /unsilence; vmalert, for the
    # alert names a silence may name.
    alertmanager_url: str
    vmalert_url: str
    # Whose messages count: Arthur's Telegram user ID. Empty: the chat ID,
    # which is the same number in a private chat with the bot.
    owner_id: str
    # How soon after one login /login may send another.
    login_every_s: float
    # Whether `python -m gate serve` runs the listener too (the default).
    listen: bool


def load_bot() -> BotSettings:
    env = os.environ.get
    return BotSettings(
        state_url=env("FERN_STATE_URL", "http://dashboard:9095/state"),
        feed_url=env("FERN_FEED_URL", "http://dashboard:9095/feed"),
        traffic_url=env("FERN_TRAFFIC_URL", "http://dashboard:9095/traffic"),
        logins_url=env("FERN_LOGINS_URL", "http://dashboard:9095/logins"),
        blackbox_url=env("FERN_BLACKBOX_URL", "http://blackbox:9115").rstrip("/"),
        alertmanager_url=env("FERN_ALERTMANAGER_URL", "http://alertmanager:9093").rstrip("/"),
        vmalert_url=env("FERN_VMALERT_URL", "http://vmalert:8880").rstrip("/"),
        owner_id=env("FERN_OWNER_ID", "").strip(),
        login_every_s=float(env("FERN_LOGIN_EVERY_S", "600")),
        listen=env("FERN_LISTEN", "true") != "false",
    )


def load() -> Settings:
    env = os.environ.get
    hour, minute = (int(p) for p in env("GATE_ROTATE_AT", "07:00").split(":"))
    deliver = env("GATE_DELIVER", "telegram")
    if deliver not in ("telegram", "log"):
        raise SystemExit(f"GATE_DELIVER must be telegram or log, not {deliver!r}")
    return Settings(
        host_label=env("HOST_LABEL", "server"),
        rotate_hour=hour,
        rotate_minute=minute,
        tz=_zone(float(env("GATE_UTC_OFFSET_HOURS", "7"))),
        deliver=deliver,
        telegram_api_url=env("TELEGRAM_API_URL", "https://api.telegram.org").rstrip("/"),
        secrets_dir=Path(env("GATE_SECRETS_DIR", "/secrets")),
        db_path=Path(env("GATE_DB", "/data/gate.db")),
        cookie_domain=env("GATE_COOKIE_DOMAIN", "").strip().lstrip("."),
        cookie_secure=env("GATE_COOKIE_SECURE", "true") != "false",
        link=env("GATE_LINK", "").strip(),
        client_ip_header=env("GATE_CLIENT_IP_HEADER", ""),
        port=int(env("GATE_PORT", "8080")),
        chat_log_url=env("GATE_CHAT_LOG_URL", "http://dashboard:9095/chat").strip(),
    )
