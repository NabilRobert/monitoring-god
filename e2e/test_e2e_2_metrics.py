"""End to end: probes and host metrics → VictoriaMetrics → vmalert →
Alertmanager → the Telegram stand-in. Needs Docker."""

import json
import time
from pathlib import Path
from typing import cast

import pytest

from e2e.stack import (
    OUT,
    compose,
    query_metrics,
    record_latency,
    text_of,
    wait_for,
    wait_for_metric,
)

pytestmark = pytest.mark.e2e


def test_host_metrics_from_vector_reach_victoriametrics(stack: Path):
    assert wait_for_metric("host_load1")
    assert wait_for_metric('host_filesystem_used_ratio{mountpoint="/"}')
    assert wait_for_metric("host_memory_oom_kill_events_total")
    # Vector only reaches the containers if their parent cgroup is included.
    assert wait_for_metric('host_cgroup_memory_current_bytes{cgroup=~"system.slice/docker-.+"}')
    assert query_metrics('host_cgroup_memory_current_bytes{cgroup="system.slice"}') == []
    # The real hostname is dropped; alerts carry HOST_LABEL instead.
    assert query_metrics('count({__name__=~"host_.+", host!=""})') == []


def test_probes_of_a_healthy_app_succeed(stack: Path):
    [result] = wait_for_metric('probe_success{app="demo-app"}')
    value = result["value"]
    assert isinstance(value, list)
    assert value[1] == "1"  # pyright: ignore[reportUnknownMemberType]
    # versions.yml sits beside apps.yml, and it isn't a list of probe targets.
    assert "skipping file" not in compose("logs", "victoriametrics")


def test_vmalert_records_the_slo_error_ratios(stack: Path):
    # Proves vmalert is running and writing its recording rules back.
    assert wait_for_metric('app:probe_error:ratio_5m{app="demo-app"}', timeout=120)


def test_version_check_reports_what_each_app_is_running(stack: Path):
    # Samples arrive every 15 minutes, so they're older than an instant query
    # looks back: read the last sample of the hour.
    def last_sample(selector: str) -> str:
        [result] = wait_for_metric(f"last_over_time({selector}[1h])", timeout=120)
        value = result["value"]
        assert isinstance(value, list)
        return str(value[1])  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]

    assert last_sample('app_version_commits_behind{app="demo-behind"}') == "3"
    assert last_sample('app_version_commits_behind{app="demo-current"}') == "0"
    no_version = 'app_version_check_unknown{app="demo-no-version",reason="version_missing"}'
    assert last_sample(no_version) == "1"
    unreachable = 'app_version_check_unknown{app="demo-unreachable",reason="app_unreachable"}'
    assert last_sample(unreachable) == "1"
    # Unknown is never reported as a commit count, least of all 0.
    for app in ("demo-no-version", "demo-unreachable"):
        assert query_metrics(f'app_version_commits_behind{{app="{app}"}}') == []


def test_app_down_pages_then_resolves(stack: Path):
    compose("stop", "demo-app")
    stopped_at = time.time()
    # 3 minutes of failed probes, plus scrape, evaluation and grouping.
    message = wait_for("🔴 <b>App Down</b> · urgent\n📍 e2e-host · demo-app", timeout=360)
    assert "demo-app is down: every probe of http://demo-app:8080/health failed" in text_of(message)
    record_latency("AppDown after stopping the app", float(message["received_at"]) - stopped_at)  # pyright: ignore[reportArgumentType]
    compose("start", "demo-app")
    wait_for("✅ <b>App Down</b> · fixed", timeout=240)


def value_of(result: list[dict[str, object]]) -> str:
    """The value of an instant query's first row, as VictoriaMetrics prints it."""
    sample = result[0]["value"]
    assert isinstance(sample, list)
    return str(cast(list[object], sample)[1])


def caddy_request(uri: str, ua: str, ip: str, status: int = 200, ctype: str = "text/html") -> str:
    """One line of the front Caddy's JSON access log."""
    return json.dumps(
        {
            "ts": time.time(),
            "logger": "http.log.access.log0",
            "msg": "handled request",
            "request": {
                "client_ip": "172.70.1.2",
                "method": "GET",
                "host": "demo.example",
                "uri": uri,
                "headers": {
                    "User-Agent": [ua],
                    "Accept": ["text/html"],
                    "Cf-Ipcountry": ["ID"],
                    "Cf-Connecting-Ip": [ip],
                },
            },
            "duration": 0.02,
            "size": 1000,
            "status": status,
            "resp_headers": {"Content-Type": [ctype]},
        }
    )


def test_traffic_from_the_caddy_log_is_counted(stack: Path):
    browser = "Mozilla/5.0 (X11; Linux x86_64) Firefox/140.0"
    lines = [
        caddy_request("/", browser, "203.0.113.1"),
        caddy_request("/about?ref=x", browser, "203.0.113.1"),  # same visitor
        caddy_request("/", browser, "203.0.113.2"),  # a second visitor
        caddy_request("/app.js", browser, "203.0.113.2", ctype="application/javascript"),
        caddy_request("/", "Googlebot/2.1", "198.51.100.5"),
        caddy_request("/wp-login.php", "Mozilla/5.0", "198.51.100.6", status=404),
    ]
    with (OUT / "caddy" / "logs" / "access.log").open("a") as f:
        f.write("".join(f"{line}\n" for line in lines))

    site = 'site="demo.example"'
    views = wait_for_metric(f"sum(fern_http_page_views_total{{{site}}})")
    assert value_of(views) == "3"
    wait_for_metric(f'fern_http_page_views_total{{{site},path="/about"}}')
    visitors = wait_for_metric(f"sum(fern_http_visitors_total{{{site}}})")
    assert value_of(visitors) == "2"
    bots = wait_for_metric(f'sum(fern_http_requests_total{{{site},agent="bot"}})')
    assert value_of(bots) == "1"
    wait_for_metric(f"fern_http_scanner_requests_total{{{site}}}")
    wait_for_metric(f'fern_http_page_views_by_country_total{{{site},country="ID"}}')
    # Only counts leave Vector: no address in any label (path is the only
    # free-text one; the dots in the pattern match any character, which is
    # stricter still).
    assert query_metrics('count({__name__=~"fern_.+", path=~".*203.0.113.*"})') == []
