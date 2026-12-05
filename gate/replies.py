"""What Fern says back to a command (gate/bot.py), as pure functions of the
dashboard's state (dashboard/state.py; its shape is in
dashboard/web/src/types.ts) or of a probe. The headline is worked out as the
page works it out (dashboard/web/src/model/status.ts), so the two agree.

Fern's voice, as in the alerts (deploy/alertmanager/templates/telegram.tmpl):
calm and short, a "~" or one emoji at most; the facts stay plain."""

import html
import re
from collections.abc import Callable
from datetime import datetime, tzinfo
from typing import Any, cast

from gate.lookup import Probe
from gate.telegram import Buttons

# The `/` menu: each command and its one line.
COMMANDS: list[tuple[str, str]] = [
    ("status", "The headline: what's paging, what needs a look, apps up, memory, disk, load"),
    ("ping", "Whether Fern is well: each part of the monitoring, her heartbeat"),
    ("alerts", "Every alert firing now, since when, with its runbook"),
    ("feed", "The last messages Fern sent, to catch up"),
    ("apps", "Each app: up or down, response time, uptime, certificate, version"),
    ("check", "Probe an app right now, e.g. after a deploy"),
    ("server", "Memory, disk, load, swap, uptime, reboot needed"),
    ("containers", "Only the containers that need a look"),
    ("traffic", "Page views per site in the last 24 h, and where visitors came from"),
    ("logins", "SSH logins and sudo alerts in the last 24 h or 7 days"),
    ("login", "A new dashboard login, pinned. Signs everyone out"),
    ("silence", "Silence one alert for a while, 24 h at most: /silence SudoCommand 1h"),
    ("silences", "What's silenced, and until when; tap to unsilence"),
    ("unsilence", "End a silence early: /unsilence 1"),
    ("help", "What each command does"),
]
# What /help says, by what Arthur wants to know (plan.md).
HELP: list[tuple[str, list[str]]] = [
    (
        "Is everything OK?",
        [
            "/status — the headline: what's paging, what needs a look, apps up, memory, disk, load",
            "/ping — whether I'm well myself: each part of the stack, my heartbeat",
        ],
    ),
    (
        "Something fired",
        [
            "/alerts — every alert firing now, since when, with its runbook",
            "/feed 10 — the last 10 messages I sent you (5 if you leave the number out)",
        ],
    ),
    (
        "Apps",
        [
            "/apps — each app: up or down, response time, uptime, certificate, version",
            "/check — pick an app to probe right now (or all), e.g. after a deploy",
            "/check <i>app</i> — probe one app without picking",
            "/check list — the app names I can check",
        ],
    ),
    (
        "Server",
        [
            "/server — memory, disk, load, swap, uptime, reboot needed",
            "/containers — only the containers that need a look",
        ],
    ),
    (
        "Visitors",
        [
            "/traffic — page views per site in the last 24 h, and the top countries; tap a site",
            "/traffic <i>site</i> — one site: views, visitors, errors, speed, top pages",
            "/traffic list — the site names I count",
        ],
    ),
    (
        "On the server",
        ["/logins 7d — SSH logins and sudo alerts in the last 7 days (24h if you leave it out)"],
    ),
    ("Access", ["/login — a new dashboard login, pinned. Asks first: it signs everyone out"]),
    (
        "Quiet",
        [
            "/silence SudoCommand 1h upgrades — silence one alert for a while (24h at most)",
            "/silences — what's silenced, and until when; tap to unsilence",
            "/unsilence 1 — end silence 1 early",
        ],
    ),
]
# Buttons in a row before the next row starts.
PER_ROW = 3
# Telegram's limit on a button's tag.
MAX_TAG_BYTES = 64
# Telegram's limit on a message is 4096 characters; this leaves room.
MAX_TEXT = 3900
# /feed shows 5 messages unless asked, and at most this many.
FEED_DEFAULT = 5
FEED_MAX = 20
# /logins lists at most this many; the rest are on the dashboard.
LOGINS_MAX = 30
# Fern's /logins: who has been on the server (deploy/vector/security.yaml).
LOGIN_MARKS = {"SSHLogin": "🔑", "SudoCommand": "🛠", "SudoAuthFailure": "⛔"}
LOGIN_RANGES = {"24h": "24 h", "7d": "7 days"}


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
        return _e(iso)
    return at.astimezone(tz).strftime("%b %-d %H:%M")


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.1f} s"


# The page's formatting (dashboard/web/src/format.ts), so the two read alike.

UNITS = ["B", "KiB", "MiB", "GiB", "TiB"]


def size(n: float | None) -> str:
    if n is None:
        return "–"
    i = 0
    while n >= 1024 and i < len(UNITS) - 1:
        n /= 1024
        i += 1
    return f"{round(n) if n >= 100 or i == 0 else f'{n:.1f}'} {UNITS[i]}"


def percent(ratio: float | None, digits: int = 0) -> str:
    return "–" if ratio is None else f"{ratio * 100:.{digits}f}%"


def ago(seconds: float | None) -> str:
    if seconds is None:
        return "never"
    s = max(0, round(seconds))
    if s < 60:
        return f"{s} s ago"
    if s < 3600:
        return f"{round(s / 60)} min ago"
    if s < 86400:
        return f"{round(s / 3600)} h ago"
    return f"{round(s / 86400)} d ago"


def span(seconds: float) -> str:
    """How long: "3 d 4 h", "2 h 5 min", "12 min"."""
    s = round(seconds)
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    if d:
        return f"{d} d {h} h"
    return f"{h} h {m} min" if h else f"{m} min"


def level(ratio: float | None, warn: float = 0.8, crit: float = 0.95) -> str:
    """The page's ring caption past a threshold: " · high", " · very high"."""
    if ratio is None or ratio < warn:
        return ""
    return " · very high" if ratio >= crit else " · high"


# ---- /help ----


def help_text() -> str:
    parts = ["Here's what I can do ~"]
    parts += [f"<b>{heading}</b>\n" + "\n".join(lines) for heading, lines in HELP]
    return "\n\n".join(parts)


def fit(text: str) -> str:
    """Within Telegram's limit, cut at a line so no tag is left open."""
    if len(text) <= MAX_TEXT:
        return text
    cut = text.rfind("\n", 0, MAX_TEXT)
    return text[: cut if cut > 0 else MAX_TEXT] + "\n… and more on the dashboard"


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
        parts.append(f"Load {h['load1']:.2f}" + (f" ({int(cpus)} CPUs)" if cpus else ""))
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
    buttons = [
        [("Alerts", "alerts"), ("Apps", "apps"), ("Server", "server")],
        [("Check apps", "check")],
    ]
    return "\n".join(lines), buttons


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


# ---- /ping ----


def ping(s: dict[str, Any]) -> str:
    parts = [_obj(p) for p in _list(s.get("pipeline"))]
    well = sum(1 for p in parts if p.get("ok"))
    head = (
        f"All {len(parts)} parts well ~"
        if well == len(parts)
        else f"{well} of {len(parts)} parts well"
    )
    lines = [f"<b>Monitoring</b> · {head}"]
    lines += [
        f"{'✅' if p.get('ok') else '❌'} {_e(p.get('name'))} · {_e(p.get('detail'))}"
        for p in parts
    ]
    age = _obj(s.get("host")).get("metrics_age_s")
    lines.append(f"Host metrics: {ago(age)}")
    return "\n".join(lines)


# ---- /apps ----


def _app_facts(a: dict[str, Any]) -> list[str]:
    facts: list[str] = []
    if not a.get("up"):
        code = a.get("status_code")
        facts += ["down", str(code) if code else "no answer"]
    elif a.get("latency_s") is not None:
        facts.append(duration(a["latency_s"]))
    uptime = a.get("uptime_24h")
    if uptime is not None:
        facts.append(f"24 h {percent(uptime, 2)}" + (" ⚠️" if uptime < 0.995 else ""))
    cert = a.get("cert_days")
    if cert is not None:
        facts.append(f"cert {int(cert)} d" + (" ⚠️" if cert < 14 else ""))
    behind = a.get("commits_behind")
    if behind == 0:
        facts.append("on main")
    elif isinstance(behind, int | float):
        facts.append(f"{plural(int(behind), 'commit')} behind main")
    elif a.get("version_unknown"):
        facts.append("version unknown")
    return facts


def apps(s: dict[str, Any]) -> str:
    rows = sorted((_obj(a) for a in _list(s.get("apps"))), key=lambda a: bool(a.get("up")))
    if not rows:
        return "No apps are probed yet: add them to deploy/targets/apps.yml."
    up = sum(1 for a in rows if a.get("up"))
    lines = [f"<b>Apps</b> · {up} of {len(rows)} up"]
    for a in rows:
        facts = " · ".join(_e(f) for f in _app_facts(a))
        lines.append(f"{'✅' if a.get('up') else '❌'} <b>{_e(a.get('app'))}</b> · {facts}")
    return "\n".join(lines)


# ---- /server ----


def _ratio_line(label: str, used: float | None, total: float | None) -> str | None:
    if used is None or not total:
        return None
    ratio = used / total
    return f"{label} {percent(ratio)}{level(ratio)} · {size(used)} of {size(total)}"


def _load_line(h: dict[str, Any], cpus: Any) -> str | None:
    if h.get("load1") is None:
        return None
    line = f"Load {h['load1']:.2f}"
    if cpus:
        per_cpu = h["load1"] / cpus
        line += f" · {per_cpu:.2f} per CPU{level(per_cpu, 1, 2)} ({int(cpus)} CPUs)"
    if h.get("load5") is not None:
        line += f" · 5 min {h['load5']:.2f}"
    return line


def server(s: dict[str, Any]) -> str:
    h, srv = _obj(s.get("host")), _obj(s.get("server"))
    total, available = h.get("memory_total"), h.get("memory_available")
    disk_total, disk_ratio = h.get("disk_total"), h.get("disk_used_ratio")
    lines: list[str | None] = [
        f"<b>Server</b> · {_e(s.get('host_label', 'server'))}",
        _ratio_line(
            "Memory", total - available if total and available is not None else None, total
        ),
        _ratio_line(
            "Disk",
            disk_total * disk_ratio if disk_total and disk_ratio is not None else None,
            disk_total,
        ),
        _load_line(h, srv.get("cpus")),
        _ratio_line("Swap", h.get("swap_used") or 0, h.get("swap_total"))
        if h.get("swap_total")
        else "Swap: none set up",
    ]
    up: list[str] = []
    if srv.get("uptime_s") is not None:
        up.append(f"Up {span(srv['uptime_s'])}")
    if srv.get("reboot_required") is not None:
        up.append("reboot needed ⚠️" if srv["reboot_required"] else "no reboot needed")
    lines.append(" · ".join(up) or None)
    if h.get("oom_kills_24h") is not None:
        lines.append(f"Out-of-memory kills in 24 h: {int(h['oom_kills_24h'])}")
    failed = [str(u) for u in _list(s.get("failed_units"))]
    if failed:
        lines.append(f"Failed services: {_e(', '.join(failed))}")
    return "\n".join(line for line in lines if line)


# ---- /containers ----


def _container(c: dict[str, Any]) -> str:
    state = str(c.get("state") or "stopped")
    if state == "running":
        word = str(c.get("health") or "running")
    else:
        code = c.get("exit_code")
        word = state + (f" (exit code {code})" if code is not None else "")
    restarts = c.get("restarts")
    more = f" · {plural(int(restarts), 'restart')}" if restarts else ""
    return f"❌ {_e(c.get('name'))} · {_e(word)}{more}"


def containers(s: dict[str, Any]) -> str:
    rows = [_obj(c) for c in _list(s.get("containers"))]
    if not rows:
        return "I don't have the container list yet: the host collector hasn't reported (/ping)."
    running = sum(1 for c in rows if c.get("state") == "running")
    look = [c for c in rows if c.get("attention")]
    if not look:
        return f"Nothing needs a look: {running} of {plural(len(rows), 'container')} running ~"
    lines = [f"<b>Containers</b> · {len(look)} of {len(rows)} need a look"]
    lines += [_container(c) for c in look]
    return "\n".join(lines)


# ---- /feed ----


def _feed_item(m: dict[str, Any], tz: tzinfo) -> str:
    labels = _obj(m.get("commonLabels"))
    alerts = [_obj(a) for a in _list(m.get("alerts"))]
    first = _obj(alerts[0].get("labels")) if alerts else {}
    name = labels.get("alertname") or first.get("alertname") or "Alert"
    resolved = m.get("status") == "resolved"
    mark = "✅" if resolved else "🔴" if labels.get("severity") == "page" else "🟡"
    at = m.get("received_at")
    when_ = (
        datetime.fromtimestamp(at, tz).strftime("%b %-d %H:%M")
        if isinstance(at, int | float)
        else "?"
    )
    head = f"<b>{_e(spaced(str(name)))}</b>" + (" resolved" if resolved else "")
    where = [labels.get("app"), labels.get("user") and f"user {labels['user']}"]
    where.append(len(alerts) > 1 and f"{len(alerts)} alerts")
    meta = "".join(f" · {_e(w)}" for w in where if w)
    return f"{mark} {when_} · {head}{meta}"


def feed(items: list[dict[str, Any]], n: int, older: bool, tz: tzinfo) -> tuple[str, Buttons]:
    """`items` newest first, at least n+1 of them when there are more."""
    shown = items[:n]
    if not shown:
        return (
            "Nothing older: that's the last 30 days."
            if older
            else "No messages in the last 30 days."
        ), []
    title = (
        f"The {plural(len(shown), 'message')} before those"
        if older
        else f"The last {plural(len(shown), 'message')} I sent"
    )
    text = f"<b>{title}</b>\n" + "\n".join(_feed_item(m, tz) for m in shown)
    if len(items) <= n:
        return text, []
    return text, [[(f"{n} more", f"feed:{n}:{shown[-1].get('id')}")]]


def feed_count(arg: str) -> int:
    """/feed 10 shows 10; no number, or nonsense, shows 5; never more than 20."""
    return min(int(arg), FEED_MAX) if arg.isdigit() and int(arg) > 0 else FEED_DEFAULT


# ---- /traffic ----


def country(code: str) -> str:
    """ "ID" as its flag and code; Cloudflare's own codes as words."""
    if code == "T1":
        return "Tor"
    if len(code) != 2 or not code.isascii() or not code.isalpha() or code == "XX":
        return "Unknown"
    flag = "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in code.upper())
    return f"{flag} {code.upper()}"


def _tops(rows: list[Any], key: str, label: Callable[[str], str]) -> str:
    return " · ".join(
        f"{label(str(_obj(r).get(key, '')))} {int(_obj(r).get('views', 0)):,}" for r in rows[:3]
    )


def site_names(summary: dict[str, Any]) -> list[str]:
    return [str(_obj(r).get("site")) for r in _list(summary.get("sites")) if _obj(r).get("site")]


def match_site(arg: str, names: list[str]) -> list[str]:
    """A full name, or its first part: "shop" for shop.example.org."""
    want = arg.lower().strip()
    exact = [n for n in names if n.lower() == want]
    return exact or [n for n in names if n.lower().split(".")[0] == want]


def traffic_summary(summary: dict[str, Any]) -> tuple[str, Buttons]:
    rows = [_obj(r) for r in _list(summary.get("sites"))]
    if not rows:
        return "No traffic counted in the last 24 h.", []
    lines = ["<b>Visitors, last 24 h</b>"]
    for r in rows:
        visitors = round(float(r.get("visitors_per_day") or 0))
        views = int(r.get("views") or 0)
        lines.append(
            f"{_e(r.get('site'))} · {views:,} view{'' if views == 1 else 's'}"
            f" · {visitors:,} visitor{'' if visitors == 1 else 's'}"
        )
    countries = _list(summary.get("countries"))
    if countries:
        lines.append(f"Top countries: {_e(_tops(countries, 'country', country))}")
    picks = [(n, t) for n in site_names(summary) if len((t := f"traffic:{n}").encode()) <= 64]
    rows_ = [picks[i : i + 2] for i in range(0, len(picks), 2)]
    return "\n".join(lines), rows_


def traffic_site(detail: dict[str, Any]) -> str:
    r = _obj(detail.get("site"))
    visitors = round(float(r.get("visitors_per_day") or 0))
    lines = [
        f"<b>{_e(r.get('site'))}</b> · last 24 h",
        f"Page views {int(r.get('views') or 0):,} · visitors {visitors:,}",
    ]
    speed = [f"Server errors {percent(r.get('error_ratio'), 1)}"]
    if r.get("p95_s") is not None:
        speed.append(f"slowest 5% over {duration(r['p95_s'])}")
    lines.append(" · ".join(speed))
    pages = _list(detail.get("top_pages"))
    if pages:
        lines.append(f"Top pages: {_e(_tops(pages, 'path', str))}")
    countries = _list(detail.get("countries"))
    if countries:
        lines.append(f"Top countries: {_e(_tops(countries, 'country', country))}")
    return "\n".join(lines)


def site_list(names: list[str]) -> str:
    if not names:
        return "No traffic counted in the last 24 h."
    return "I count:\n" + "\n".join(_e(n) for n in names)


def no_such_site(arg: str, names: list[str], matches: list[str]) -> str:
    if matches:
        return f"More than one site starts with {_e(arg)}: {_e(', '.join(matches))}. Say which."
    return f"I don't count a site called {_e(arg)}.\n\n{site_list(names)}"


# ---- /logins ----


def logins_range(arg: str) -> str:
    """ "7d" (or "7", "week") for a week; anything else is the last 24 h."""
    return "7d" if arg.strip().lower() in ("7d", "7", "week", "7days") else "24h"


def _login_events(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each event once, newest first: a repeated message carries the same ones."""
    seen: set[str] = set()
    events: list[dict[str, Any]] = []
    for m in items:
        for a in (_obj(x) for x in _list(m.get("alerts"))):
            labels = _obj(a.get("labels"))
            if a.get("status") != "firing" or labels.get("alertname") not in LOGIN_MARKS:
                continue
            summary = str(_obj(a.get("annotations")).get("summary", ""))
            key = str(labels.get("event_id") or f"{a.get('startsAt')}|{summary}")
            if key not in seen:
                seen.add(key)
                events.append(a)
    return sorted(events, key=lambda a: str(a.get("startsAt", "")), reverse=True)


def logins(items: list[dict[str, Any]], range_name: str, tz: tzinfo) -> tuple[str, Buttons]:
    span_ = LOGIN_RANGES.get(range_name, "24 h")
    buttons: Buttons = [[("24 h", "logins:24h"), ("7 days", "logins:7d")]]
    events = _login_events(items)
    if not events:
        return f"No SSH logins or sudo in the last {span_}. All quiet~", buttons
    lines = [f"<b>Logins and sudo, last {span_}</b> · {len(events)}"]
    for a in events[:LOGINS_MAX]:
        labels, notes = _obj(a.get("labels")), _obj(a.get("annotations"))
        mark = LOGIN_MARKS.get(str(labels.get("alertname")), "•")
        what = notes.get("summary") or spaced(str(labels.get("alertname")))
        lines.append(f"{mark} {when(str(a.get('startsAt', '')), tz)} · {_e(what)}")
    if len(events) > LOGINS_MAX:
        lines.append(f"… {len(events) - LOGINS_MAX} more on the dashboard")
    return "\n".join(lines), buttons
