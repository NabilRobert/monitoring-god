"""Silences from the chat (plan.md step 4, ADR-016): /silence, /silences,
/unsilence. Through Alertmanager's API, as `amtool silence` does
(docs/runbook-deploy.md).

The rules: one alert name at a time, for 5 minutes to 24 hours, and never
FernHeartbeat (silencing it would set off the outside alarm, ADR-015).
The name must be one the rules define, so a typo can't silence nothing."""

import html
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any, cast

from gate.lookup import SourceDown
from gate.telegram import Buttons

# The alerts Vector raises itself (deploy/vector/security.yaml); vmalert's
# come from its own API.
SECURITY_ALERTS = frozenset(
    {"SSHLogin", "SudoCommand", "SudoAuthFailure", "SSHFailedLoginFlood", "NewListeningPort"}
)
# Never silenced from the chat: a silence on it sets off "Fern is down".
NEVER = frozenset({"FernHeartbeat"})
MIN_S = 5 * 60
MAX_S = 24 * 3600
CREATED_BY = "Fern (Telegram)"
WHY_MAX = 200

SILENCE_BUTTONS: Buttons = [[("Silence", "silence:yes"), ("Cancel", "silence:no")]]
SILENCE_CANCELLED = "Okay, nothing silenced."
SILENCE_EXPIRED = "That button has expired. Send /silence again if you still want it."
USAGE = (
    "Say which alert and for how long, at most 24h: /silence SudoCommand 1h upgrades\n"
    "/silences lists what's silenced now."
)


@dataclass(frozen=True)
class Request:
    """A /silence waiting for its Silence button."""

    alert: str
    seconds: int
    why: str


def _e(value: Any) -> str:
    return html.escape(str(value), quote=False)


def _obj(value: Any) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return cast(list[Any], value) if isinstance(value, list) else []


# ---- Reading what Arthur typed ----


def parse_duration(text: str) -> int | None:
    """ "90m", "1h", "2h30m", "1d" in seconds; None for anything else."""
    parts = re.fullmatch(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?", text.strip().lower())
    if not parts or not any(parts.groups()):
        return None
    d, h, m = (int(g or 0) for g in parts.groups())
    return d * 86400 + h * 3600 + m * 60


def spoken(seconds: float) -> str:
    """ "1 h 30 min", "45 min", "24 h"."""
    h, m = int(seconds) // 3600, int(seconds) % 3600 // 60
    return " ".join(p for p in (h and f"{h} h", m and f"{m} min") if p) or "0 min"


def read_request(arg: str, known: set[str]) -> Request | str:
    """The request, or what to say back when it can't be one."""
    words = arg.split(maxsplit=2)
    if len(words) < 2:
        return USAGE
    name, length = words[0], words[1]
    why = words[2][:WHY_MAX] if len(words) > 2 else ""
    match = next((k for k in known if k.lower() == name.lower()), None)
    if match in NEVER or name in NEVER:
        return (
            "I won't silence FernHeartbeat: the outside check would think I'm down. "
            "See docs/runbooks/fern-heartbeat.md."
        )
    if match is None:
        return f"I don't know an alert called {_e(name)}. I know:\n" + ", ".join(
            sorted(known - NEVER)
        )
    seconds = parse_duration(length)
    if seconds is None:
        return f"I can't read {_e(length)} as a time: try 30m, 2h or 1h30m."
    if not MIN_S <= seconds <= MAX_S:
        return "A silence from here lasts 5 minutes to 24 hours."
    return Request(match, seconds, why)


def confirm(r: Request, firing: bool | None) -> str:
    """The question, saying whether it fires now (None: couldn't tell)."""
    why = f" ({_e(r.why)})" if r.why else ""
    now = {True: " It's firing now.", False: " It isn't firing now.", None: ""}[firing]
    return f"Silence <b>{_e(r.alert)}</b> for {spoken(r.seconds)}{why}?{now}"


def silenced(r: Request, until: float, tz: tzinfo) -> str:
    at = datetime.fromtimestamp(until, tz).strftime("%b %-d %H:%M")
    return f"Silenced {_e(r.alert)} until {at}. /silences to end it early~"


# ---- What's silenced ----


def _matchers(s: dict[str, Any]) -> str:
    out: list[str] = []
    for m in (_obj(x) for x in _list(s.get("matchers"))):
        op = ("=~" if m.get("isRegex") else "=") if m.get("isEqual", True) else "!="
        if m.get("isRegex") and not m.get("isEqual", True):
            op = "!~"
        name, value = m.get("name"), m.get("value")
        out.append(str(value) if name == "alertname" and op == "=" else f"{name}{op}{value}")
    return ", ".join(out) or "everything"


def _ends(s: dict[str, Any]) -> float:
    try:
        # Go writes up to 9 fractional digits; Python reads at most 6.
        text = re.sub(r"(\.\d{6})\d+", r"\1", str(s.get("endsAt", "")))
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return 0.0


def current(silences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Active and pending, ending soonest first: /silences numbers them so."""
    live = [s for s in silences if _obj(s.get("status")).get("state") in ("active", "pending")]
    return sorted(live, key=_ends)


def listing(silences: list[dict[str, Any]], tz: tzinfo) -> tuple[str, Buttons]:
    rows = current(silences)
    if not rows:
        return "Nothing is silenced. Every alert comes through~", []
    lines = [f"<b>Silenced now</b> · {len(rows)}"]
    for i, s in enumerate(rows, 1):
        until = datetime.fromtimestamp(_ends(s), tz).strftime("%b %-d %H:%M")
        extra = [s.get("comment"), s.get("createdBy") and f"by {s['createdBy']}"]
        more = "".join(f" · {_e(x)}" for x in extra if x)
        lines.append(f"{i}. <b>{_e(_matchers(s))}</b> · until {until}{more}")
    picks = [(f"Unsilence {i}", f"unsilence:{s.get('id')}") for i, s in enumerate(rows, 1)]
    return "\n".join(lines), [picks[i : i + 3] for i in range(0, len(picks), 3)]


def find(silences: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    """By its number in /silences, or the start of its ID (4 characters at least)."""
    rows = current(silences)
    if key.isdigit() and 1 <= int(key) <= len(rows):
        return rows[int(key) - 1]
    if len(key) >= 4:
        hits = [s for s in rows if str(s.get("id", "")).startswith(key)]
        return hits[0] if len(hits) == 1 else None
    return None


def firing_names(state: dict[str, Any]) -> set[str]:
    """The alert names firing now, from the dashboard's state."""
    return {str(_obj(_obj(a).get("labels")).get("alertname")) for a in _list(state.get("firing"))}


def ended(s: dict[str, Any]) -> str:
    return f"Unsilenced {_e(_matchers(s))}. Its alerts come through again."


def no_such(key: str) -> str:
    return f"There's no silence {_e(key)} now. /silences lists them."


# ---- Alertmanager ----


class Alertmanager:
    def __init__(self, url: str) -> None:
        self._url = url.rstrip("/")

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        req = urllib.request.Request(
            f"{self._url}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read()
        except Exception as e:  # noqa: BLE001
            raise SourceDown(f"Alertmanager didn't answer ({type(e).__name__})") from None
        return json.loads(raw) if raw else None

    def silences(self) -> list[dict[str, Any]]:
        return [_obj(s) for s in _list(self._call("GET", "/api/v2/silences"))]

    def silence(self, r: Request, now: float) -> float:
        """Silences the alert from now; returns when it ends."""
        start = datetime.fromtimestamp(now, UTC)
        end = start + timedelta(seconds=r.seconds)
        self._call(
            "POST",
            "/api/v2/silences",
            {
                "matchers": [
                    {"name": "alertname", "value": r.alert, "isRegex": False, "isEqual": True}
                ],
                "startsAt": start.isoformat(),
                "endsAt": end.isoformat(),
                "createdBy": CREATED_BY,
                "comment": r.why or "from Telegram",
            },
        )
        return end.timestamp()

    def expire(self, silence_id: str) -> None:
        self._call("DELETE", f"/api/v2/silence/{urllib.parse.quote(silence_id, safe='')}")


def rule_names(vmalert_url: str) -> set[str]:
    """Every alert the rules can raise: vmalert's, and Vector's own."""
    try:
        with urllib.request.urlopen(f"{vmalert_url.rstrip('/')}/api/v1/rules", timeout=10) as r:
            body: Any = json.load(r)
    except Exception as e:  # noqa: BLE001
        raise SourceDown(f"vmalert didn't answer ({type(e).__name__})") from None
    names = {
        str(rule.get("name"))
        for group in _list(_obj(_obj(body).get("data")).get("groups"))
        for rule in (_obj(x) for x in _list(_obj(group).get("rules")))
        if rule.get("type") == "alerting" and rule.get("name")
    }
    return names | SECURITY_ALERTS
