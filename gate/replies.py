"""What Fern says back to a command (gate/bot.py), as pure functions of the
dashboard's state (dashboard/state.py; its shape is in
dashboard/web/src/types.ts) or of a probe. The headline is worked out as the
page works it out (dashboard/web/src/model/status.ts), so the two agree.

Fern's voice, as in the alerts (deploy/alertmanager/templates/telegram.tmpl):
calm and short, a "~" or one emoji at most; the facts stay plain."""

import html
import re
from datetime import datetime, tzinfo
from typing import Any, cast

from gate.lookup import Probe
from gate.telegram import Buttons

# The `/` menu, and the order /help lists them in.
COMMANDS: list[tuple[str, str]] = [
    ("status", "The headline: what's paging, what needs a look, apps up, memory, disk, load"),
    ("alerts", "Every alert firing now, since when, with its runbook"),
    ("check", "Probe an app right now, e.g. after a deploy"),
    ("login", "A new dashboard login, pinned. Signs everyone out"),
    ("help", "What each command does"),
]
# Buttons in a row before the next row starts.
PER_ROW = 3
# Telegram's limit on a button's tag.
MAX_TAG_BYTES = 64


def _obj(value: Any) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return cast(list[Any], value) if isinstance(value, list) else []


def _e(value: Any) -> str:
    """Text between tags; an attribute (the runbook's href) uses html.escape."""
    return html.escape(str(value), quote=False)


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def spaced(name: str) -> str:
    """An alert's name as words: AppDown reads "App Down", as in the alerts' headlines."""
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", name))


def when(iso: str, tz: tzinfo) -> str:
    """Alertmanager's RFC 3339 time as "Dec 5 08:50", in Arthur's zone."""
    try:
        # Go writes up to 9 fractional digits; Python reads at most 6.
        at = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", iso))
    except ValueError:
        return iso
    return at.astimezone(tz).strftime("%b %-d %H:%M")


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.1f} s"


# ---- /help ----


def help_text() -> str:
    lines = ["Here's what I can do ~", ""]
    for command, what in COMMANDS:
        lines.append(f"/{command} — {_e(what)}")
        if command == "check":
            lines.append("/check <i>app</i> — probe one app without picking")
            lines.append("/check list — the app names I can check")
    return "\n".join(lines)


# ---- /status ----


def _live(s: dict[str, Any]) -> list[dict[str, Any]]:
    return [_obj(a) for a in _list(s.get("firing")) if not _obj(a).get("muted")]


def _is_page(alert: dict[str, Any]) -> bool:
    return _obj(alert.get("labels")).get("severity") == "page"


def headline(s: dict[str, Any]) -> str:
    live = _live(s)
    pages = sum(1 for a in live if _is_page(a))
    overall = s.get("overall")
    if overall == "critical":
        if pages:
            return f"{plural(pages, 'alert')} paging"
        down = [str(_obj(p).get("name")) for p in _list(s.get("pipeline")) if not _obj(p).get("ok")]
        return f"Monitoring problem: {', '.join(down)}"
    if overall == "warning":
        return f"{plural(len(live) + len(_list(s.get('notes'))), 'thing')} to look at"
    return "All systems normal"


def _apps_line(s: dict[str, Any]) -> str:
    apps = [_obj(a) for a in _list(s.get("apps"))]
    if not apps:
        return "Apps: none probed yet"
    down = [str(a.get("app")) for a in apps if not a.get("up")]
    line = f"Apps: {len(apps) - len(down)} of {len(apps)} up"
    return f"{line} · down: {_e(', '.join(down))}" if down else line


def _host_line(s: dict[str, Any]) -> str:
    h = _obj(s.get("host"))
    parts: list[str] = []
    total, available = h.get("memory_total"), h.get("memory_available")
    if total and available is not None:
        parts.append(f"Memory {(total - available) / total:.0%}")
    if h.get("disk_used_ratio") is not None:
        parts.append(f"Disk {h['disk_used_ratio']:.0%}")
    if h.get("load1") is not None:
        cpus = _obj(s.get("server")).get("cpus")
        parts.append(f"Load {h['load1']:.2f}" + (f" ({cpus} CPUs)" if cpus else ""))
    return " · ".join(parts) or "Host: no figures yet"


def status(s: dict[str, Any]) -> tuple[str, Buttons]:
    live = _live(s)
    pages = sum(1 for a in live if _is_page(a))
    muted = len(_list(s.get("firing"))) - len(live)
    look = len(live) - pages + len(_list(s.get("notes")))
    mark = {"critical": "🔴", "warning": "🟡"}.get(str(s.get("overall")), "🟢")
    lines = [
        f"{mark} <b>{_e(headline(s))}</b> · {_e(s.get('host_label', 'server'))}",
        _apps_line(s),
        _host_line(s),
        f"Paging {pages} · To look at {look} · Muted {muted}",
    ]
    return "\n".join(lines), [[("Alerts", "alerts"), ("Check apps", "check")]]


# ---- /alerts ----


def _alert(a: dict[str, Any], tz: tzinfo) -> str:
    labels = _obj(a.get("labels"))
    mark = "🔴" if _is_page(a) else "🟡"
    where = [
        labels.get("app"),
        labels.get("user") and f"user {labels['user']}",
        labels.get("source") and f"from {labels['source']}",
    ]
    meta = " · ".join(_e(w) for w in where if w)
    head = f"{mark} <b>{_e(spaced(str(labels.get('alertname', 'Alert'))))}</b>"
    head += f" · {meta}" if meta else ""
    head += f" · since {when(str(a.get('startsAt', '')), tz)}"
    head += " · muted" if a.get("muted") else ""
    lines = [head]
    if a.get("summary"):
        lines.append(f"<blockquote>{_e(a['summary'])}</blockquote>")
    runbook = str(a.get("runbook", ""))
    if runbook.startswith("https://"):
        lines.append(f'📖 <a href="{html.escape(runbook)}">Runbook</a>')
    return "\n".join(lines)


def alerts(s: dict[str, Any], tz: tzinfo) -> str:
    firing = [_obj(a) for a in _list(s.get("firing"))]
    notes = [str(n) for n in _list(s.get("notes"))]
    if not firing and not notes:
        return "Nothing is firing. All quiet~"
    # Live ones first, paging before the rest; muted last.
    firing.sort(key=lambda a: (bool(a.get("muted")), not _is_page(a)))
    live = len(_live(s))
    parts = [f"<b>Firing now</b> · {live} live, {len(firing) - live} muted"]
    parts += [_alert(a, tz) for a in firing]
    if notes:
        parts.append(
            "<b>Seen here only</b> · no alert covers these\n"
            + "\n".join(f"• {_e(n)}" for n in notes)
        )
    return "\n\n".join(parts)


# ---- /check ----


def app_targets(s: dict[str, Any]) -> dict[str, str]:
    """Each probed app's name and the URL its probe asks, as the dashboard
    reports them (the `app` labels in deploy/targets/apps.yml)."""
    out: dict[str, str] = {}
    for a in _list(s.get("apps")):
        name, target = _obj(a).get("app"), _obj(a).get("instance")
        if name and target:
            out.setdefault(str(name), str(target))
    return out


def _tag(app: str) -> str | None:
    tag = f"check:{app}"
    return tag if len(tag.encode()) <= MAX_TAG_BYTES else None


def check_picker(names: list[str]) -> tuple[str, Buttons]:
    if not names:
        return "No apps are probed yet: add them to deploy/targets/apps.yml.", []
    picks = [(n, t) for n in names if (t := _tag(n))]
    rows = [picks[i : i + PER_ROW] for i in range(0, len(picks), PER_ROW)]
    return "Which app should I check?", [*rows, [("All", "check:*")]]


def check_list(names: list[str]) -> str:
    if not names:
        return "No apps are probed yet: add them to deploy/targets/apps.yml."
    return "I can check:\n" + "\n".join(_e(n) for n in names)


def unknown_app(name: str, names: list[str]) -> str:
    return f"I don't know an app called {_e(name)}.\n\n{check_list(names)}"


def not_probed(name: str) -> str:
    return f"{_e(name)} isn't probed any more. /check list has the ones that are."


def check_result(probes: list[Probe], again: str) -> tuple[str, Buttons]:
    lines = ["<b>Checked just now</b>"]
    for p in probes:
        word = "up" if p.up else "down"
        code = str(p.code) if p.code else "no answer"
        lines.append(
            f"{'✅' if p.up else '❌'} {_e(p.app)} · {word} · {code} · {duration(p.seconds)}"
        )
    return "\n".join(lines), [[("Again", again)]]


# ---- /login ----

LOGIN_CONFIRM = "This sends a new login and signs everyone out, you too. Go ahead?"
LOGIN_BUTTONS: Buttons = [[("New login", "login:yes"), ("Cancel", "login:no")]]
LOGIN_DONE = "Done. The new login is pinned at the top of the chat."
LOGIN_FAILED = "I couldn't send it, so the old login still works. Try again in a minute."
LOGIN_CANCELLED = "Okay, nothing changed."
LOGIN_EXPIRED = "That button has expired. Send /login again if you still want a new one."


def login_too_soon(minutes_ago: int) -> str:
    return (
        f"A new login went out {plural(minutes_ago, 'minute')} ago; it's pinned at the top. "
        "Ask again in a few minutes if you still need one."
    )


# ---- When a source is down ----


def trouble(what: str) -> str:
    return f"I can't tell right now: {_e(what)}. Try again in a minute."
