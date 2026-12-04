"""Everything the page shows, as one JSON document, built from the sources.

Each section is built on its own: if VictoriaMetrics doesn't answer, the
alerts and the containers still show, with the failure said in `errors`."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from dashboard import sources
from dashboard.config import Settings
from dashboard.jsonish import arr
from dashboard.sources import VictoriaMetrics

SLO_TARGET = 0.995  # ADR-008
COLLECTOR_STALE_S = 180
VECTOR_STALE_S = 120
VERSION_CHECK_STALE_S = 3600
CGROUP_ID = re.compile(r"docker-([0-9a-f]{64})\.scope")
PROBE = 'job="probe"'
# Fern's heartbeat (ADR-015) always fires: it's a check, not news.
HEARTBEAT = "FernHeartbeat"


@dataclass
class Context:
    settings: Settings
    vm: VictoriaMetrics
    now: float
    errors: dict[str, str]


def _section[T](ctx: Context, name: str, build: Callable[[], T], fallback: T) -> T:
    try:
        return build()
    except sources.SourceError as e:
        ctx.errors[name] = str(e)
        return fallback


def _by(rows: list[tuple[dict[str, str], float]], *keys: str) -> dict[tuple[str, ...], float]:
    return {tuple(labels.get(k, "") for k in keys): v for labels, v in rows}


def apps(ctx: Context) -> list[dict[str, Any]]:
    vm = ctx.vm
    up = vm.instant(f"probe_success{{{PROBE}}}")
    code = _by(vm.instant(f"probe_http_status_code{{{PROBE}}}"), "app", "instance")
    latency = _by(vm.instant(f"probe_duration_seconds{{{PROBE}}}"), "app", "instance")
    cert = _by(
        vm.instant("(min by (app, instance) (probe_ssl_earliest_cert_expiry) - time()) / 86400"),
        "app",
        "instance",
    )
    day = _by(vm.instant(f"avg by (app) (avg_over_time(probe_success{{{PROBE}}}[24h]))"), "app")
    month = _by(vm.instant(f"avg by (app) (avg_over_time(probe_success{{{PROBE}}}[28d]))"), "app")
    behind = _by(vm.instant("max by (app) (last_over_time(app_version_commits_behind[1h]))"), "app")
    unknown = {
        labels.get("app", ""): labels.get("reason", "unknown")
        for labels, v in vm.instant(
            "max by (app, reason) (last_over_time(app_version_check_unknown[1h]))"
        )
        if v > 0
    }
    trend = {
        labels.get("app", ""): points
        for labels, points in vm.series(
            f"max by (app) (avg_over_time(probe_duration_seconds{{{PROBE}}}[10m]))", now=ctx.now
        )
    }
    outages = {
        labels.get("app", ""): [t for t, v in points if v == 0]
        for labels, points in vm.series(
            f"min by (app) (min_over_time(probe_success{{{PROBE}}}[10m]))", now=ctx.now
        )
    }
    out: list[dict[str, Any]] = []
    for labels, ok in sorted(up, key=lambda r: r[0].get("app", "")):
        app, inst = labels.get("app", ""), labels.get("instance", "")
        avail = month.get((app,))
        out.append(
            {
                "app": app,
                "instance": inst,
                "up": ok == 1,
                "status_code": code.get((app, inst)),
                "latency_s": latency.get((app, inst)),
                "cert_days": cert.get((app, inst)),
                "uptime_24h": day.get((app,)),
                "availability_28d": avail,
                "budget_left": None if avail is None else 1 - (1 - avail) / (1 - SLO_TARGET),
                "commits_behind": behind.get((app,)),
                "version_unknown": unknown.get(app),
                "latency_24h": trend.get(app, []),
                "outages_24h": outages.get(app, []),
            }
        )
    return out


def host(ctx: Context) -> dict[str, Any]:
    vm = ctx.vm
    q = vm.scalar
    last = q("time() - max(tlast_over_time(host_load1[1h]))")

    def trend(query: str) -> list[tuple[float, float]]:
        rows = vm.series(query, now=ctx.now)
        return rows[0][1] if rows else []

    return {
        "memory_total": q("max(host_memory_total_bytes)"),
        "memory_available": q("max(host_memory_available_bytes)"),
        "swap_total": q("max(host_memory_swap_total_bytes)"),
        "swap_used": q("max(host_memory_swap_used_bytes)"),
        "disk_total": q('max(host_filesystem_total_bytes{mountpoint="/"})'),
        "disk_used_ratio": q('max(host_filesystem_used_ratio{mountpoint="/"})'),
        "load1": q("max(host_load1)"),
        "load5": q("max(host_load5)"),
        "load15": q("max(host_load15)"),
        "oom_kills_24h": q("sum(increase_prometheus(host_memory_oom_kill_events_total[24h]))"),
        "metrics_age_s": last,
        "memory_24h": trend(
            "1 - max(avg_over_time(host_memory_available_bytes[10m]))"
            " / max(avg_over_time(host_memory_total_bytes[10m]))"
        ),
        "disk_24h": trend('max(max_over_time(host_filesystem_used_ratio{mountpoint="/"}[10m]))'),
        "load_24h": trend("max(max_over_time(host_load1[10m]))"),
    }


def container_usage(ctx: Context) -> dict[str, dict[str, float]]:
    """Memory and CPU per container ID, from Vector's cgroup metrics."""
    usage: dict[str, dict[str, float]] = {}
    for metric, query in (
        ("memory", "host_cgroup_memory_current_bytes"),
        ("cpu", "rate(host_cgroup_cpu_usage_seconds_total[5m])"),
    ):
        for labels, v in ctx.vm.instant(query):
            if m := CGROUP_ID.search(labels.get("cgroup", "")):
                usage.setdefault(m.group(1), {})[metric] = v
    return usage


def containers(
    host_report: dict[str, Any] | None, usage: dict[str, dict[str, float]]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    listed: list[dict[str, Any]] = (host_report or {}).get("containers") or []
    seen: set[str] = set()
    for c in listed:
        cid = str(c.get("id", ""))
        seen.add(cid)
        out.append({**c, "id": cid[:12], **usage.get(cid, {})})
    for cid, u in usage.items():  # running, but not in the report (or no report)
        if cid not in seen:
            out.append({"id": cid[:12], "name": cid[:12], "state": "running", **u})

    for c in out:
        c["attention"] = needs_a_look(c)
    out.sort(key=lambda c: (not c["attention"], -float(c.get("memory") or 0)))
    return out


def heartbeat_beats(alerts: list[dict[str, Any]] | None) -> bool:
    """Alertmanager holds the heartbeat, unmuted, so it is passing it on. A
    silence on it would set off the outside alarm, so a muted one is red."""
    return any(a["labels"].get("alertname") == HEARTBEAT and not a["muted"] for a in alerts or [])


def pipeline(
    ctx: Context,
    host_data: dict[str, Any],
    host_report: dict[str, Any] | None,
    alerts: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    vm_ok = "host" not in ctx.errors or "apps" not in ctx.errors
    metrics_age = host_data.get("metrics_age_s")
    blackbox = version_age = None
    if vm_ok:
        blackbox = _section(ctx, "pipeline", lambda: ctx.vm.scalar('max(up{job="blackbox"})'), None)
        version_age = _section(
            ctx,
            "pipeline",
            lambda: ctx.vm.scalar(
                'time() - max(tlast_over_time({__name__=~"app_version_commits_behind'
                '|app_version_check_unknown"}[2h]))'
            ),
            None,
        )
    report_age = ctx.now - float(host_report["generated_at"]) if host_report else None

    def row(name: str, ok: bool, detail: str) -> dict[str, Any]:
        return {"name": name, "ok": ok, "detail": detail}

    return [
        row("Alertmanager", alerts is not None, "delivers alerts to Telegram"),
        row(
            "Heartbeat",
            heartbeat_beats(alerts),
            "tells the outside check Fern is alive, every minute",
        ),
        row("VictoriaMetrics", vm_ok, "stores metrics for 30 days"),
        row(
            "vmalert",
            sources.reachable(f"{ctx.settings.vmalert_url}/health"),
            "evaluates the rules",
        ),
        row(
            "Vector",
            metrics_age is not None and metrics_age < VECTOR_STALE_S,
            "security detection and host metrics",
        ),
        row("Blackbox", blackbox == 1, "probes the apps"),
        row(
            "Version check",
            version_age is not None and version_age < VERSION_CHECK_STALE_S,
            "compares each app with GitHub",
        ),
        row(
            "Host collector",
            report_age is not None and report_age < COLLECTOR_STALE_S,
            "containers and services, every minute",
        ),
    ]


def overall(firing: list[dict[str, Any]], notes: list[str], pipe: list[dict[str, Any]]) -> str:
    live = [a for a in firing if not a["muted"]]
    if any(a["labels"].get("severity") == "page" for a in live) or not all(p["ok"] for p in pipe):
        return "critical"
    if live or notes:
        return "warning"
    return "ok"


def needs_a_look(c: dict[str, Any]) -> bool:
    """Unhealthy, or stopped when it should run: it has a restart policy, or
    it failed. A one-off container that exited cleanly is left alone."""
    if c.get("health") == "unhealthy":
        return True
    if c.get("state") == "running":
        return False
    return c.get("restart_policy", "no") != "no" or c.get("exit_code") not in (0, None)


def notes(conts: list[dict[str, Any]], host_report: dict[str, Any] | None) -> list[str]:
    """Problems the dashboard sees that no alert covers."""
    out = [
        f"Container {c.get('name')} is unhealthy"
        if c.get("state") == "running"
        else f"Container {c.get('name')} is {c.get('state')} (exit code {c.get('exit_code')})"
        for c in conts
        if needs_a_look(c)
    ]
    for unit in arr((host_report or {}).get("failed_units")):
        out.append(f"systemd unit {unit} has failed")
    return out


def build(settings: Settings, vm: VictoriaMetrics, now: float | None = None) -> dict[str, Any]:
    ctx = Context(settings, vm, time.time() if now is None else now, {})
    report = sources.host_state(settings.host_state_path)
    app_rows = _section(ctx, "apps", lambda: apps(ctx), [])
    host_data = _section(ctx, "host", lambda: host(ctx), {})
    usage = _section(ctx, "containers", lambda: container_usage(ctx), {})
    alerts = _section(ctx, "alerts", lambda: sources.active_alerts(settings.am_url), None)
    news = [a for a in alerts or [] if a["labels"].get("alertname") != HEARTBEAT]
    conts = containers(report, usage)
    firing = [a for a in news if "event_id" not in a["labels"]]
    firing.sort(key=lambda a: (a["labels"].get("severity") != "page", a["startsAt"]))
    pipe = pipeline(ctx, host_data, report, alerts)
    dashboard_notes = notes(conts, report)
    return {
        "generated_at": ctx.now,
        "host_label": settings.host_label,
        "overall": overall(firing, dashboard_notes, pipe),
        "firing": firing,
        "events": [a for a in news if "event_id" in a["labels"]],
        "notes": dashboard_notes,
        "apps": app_rows,
        "host": host_data,
        "server": {
            "cpus": (report or {}).get("cpus"),
            "uptime_s": (report or {}).get("uptime_s"),
            "reboot_required": (report or {}).get("reboot_required"),
        },
        "containers": conts,
        "units": (report or {}).get("units") or [],
        "failed_units": (report or {}).get("failed_units") or [],
        "pipeline": pipe,
        "errors": ctx.errors,
    }
