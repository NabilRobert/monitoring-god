"""The dashboard: the Telegram copy (webhook -> store -> feed), the state it
builds from the stack, the host collector's filter, and its HTTP rules. No
Docker: fake sources, and real servers on free ports."""

import http.client
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from dashboard import collect_host, feed, sources, state
from dashboard.config import Settings
from dashboard.server import (
    CONTENT_TYPES,
    SECURITY_HEADERS,
    App,
    Handler,
    HookHandler,
    UIHandler,
    feed_window,
)
from dashboard.sources import VictoriaMetrics
from dashboard.store import FEED_RETENTION_S, Store

NOW = 1_796_400_000.0  # 2026-12-04, a Friday
CONTAINER_ID = "a" * 64


def webhook(
    status: str = "firing",
    severity: str = "page",
    alertname: str = "AppDown",
    n: int = 1,
    **labels: str,
) -> dict[str, Any]:
    common = {"alertname": alertname, "severity": severity, "host": "tern", **labels}
    alert = {
        "status": status,
        "labels": common,
        "annotations": {
            "summary": f"{labels.get('app', 'x')} is down",
            "runbook_url": "https://example.org/rb",
        },
        "startsAt": "2026-12-04T10:00:00Z",
        "endsAt": "0001-01-01T00:00:00Z",
        "generatorURL": "http://vmalert:8880/",
        "fingerprint": "f1",
    }
    return {
        "version": "4",
        "status": status,
        "receiver": "telegram-page",
        "groupLabels": {"alertname": alertname},
        "commonLabels": common,
        "commonAnnotations": {},
        "alerts": [alert] * n,
        "truncatedAlerts": 0,
    }


def settings(tmp_path: Path, gate_url: str = "") -> Settings:
    return Settings(
        host_label="tern",
        db_path=tmp_path / "dashboard.db",
        host_state_path=tmp_path / "host.json",
        vm_url="http://vm.invalid",
        am_url="http://am.invalid",
        vmalert_url="http://vmalert.invalid",
        gate_verify_url=gate_url,
        ui_port=0,
        hook_port=0,
    )


# The webhook body

NOT_WEBHOOKS: list[object] = [
    {},
    [],
    "x",
    {"version": "3", "alerts": [{}]},
    {"version": "4", "alerts": []},
]


def test_a_webhook_becomes_one_feed_entry() -> None:
    n = feed.parse(webhook(app="framed"), now=NOW)
    assert (n.status, n.severity, n.alertname, n.app, n.n_alerts) == (
        "firing",
        "page",
        "AppDown",
        "framed",
        1,
    )
    assert "framed is down" in n.search
    alert = n.payload["alerts"][0]
    assert set(alert) == {
        "status",
        "labels",
        "annotations",
        "startsAt",
        "endsAt",
    }  # no generatorURL


@pytest.mark.parametrize("body", NOT_WEBHOOKS)
def test_a_body_that_is_not_an_alertmanager_webhook_is_refused(body: object) -> None:
    with pytest.raises(feed.BadPayload):
        feed.parse(body)


def test_a_huge_group_is_capped_and_says_so() -> None:
    n = feed.parse(webhook(n=feed.MAX_ALERTS + 7))
    assert n.n_alerts == feed.MAX_ALERTS
    assert n.payload["truncated"] == 7


# The store


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "dashboard.db")
    s.add_notification(feed.parse(webhook(app="framed"), now=NOW - 300), now=NOW)
    s.add_notification(
        feed.parse(webhook(severity="ticket", alertname="DiskAlmostFull"), now=NOW - 200), now=NOW
    )
    s.add_notification(feed.parse(webhook(status="resolved", app="framed"), now=NOW - 100), now=NOW)
    return s


def test_the_feed_is_newest_first(store: Store) -> None:
    items = store.feed(since=0)
    assert [i["status"] for i in items] == ["resolved", "firing", "firing"]


@pytest.mark.parametrize(("kind", "count"), [("", 3), ("page", 1), ("ticket", 1), ("resolved", 1)])
def test_the_feed_filters_by_kind(store: Store, kind: str, count: int) -> None:
    assert len(store.feed(since=0, kind=kind)) == count


def test_the_feed_searches_summaries_and_labels(store: Store) -> None:
    assert len(store.feed(since=0, query="FRAMED")) == 2
    assert len(store.feed(since=0, query="disk")) == 1
    assert store.feed(since=0, query="100%") == []  # LIKE wildcards are literal


def test_the_feed_pages_backwards(store: Store) -> None:
    first = store.feed(since=0, limit=2)
    rest = store.feed(since=0, before_id=first[-1]["id"], limit=2)
    assert len(first) == 2 and len(rest) == 1


def test_buckets_split_page_ticket_and_resolved(store: Store) -> None:
    [bucket] = store.feed_buckets(since=NOW - 3600, bucket_s=3600)
    assert (bucket["page"], bucket["ticket"], bucket["resolved"]) == (1, 1, 1)


def test_entries_older_than_30_days_are_dropped(store: Store) -> None:
    store.add_notification(feed.parse(webhook(), now=NOW), now=NOW + FEED_RETENTION_S + 1000)
    assert len(store.feed(since=0)) == 1


def test_the_week_starts_at_midnight_wib() -> None:
    since, bucket = feed_window(7, NOW)
    assert bucket == 86400
    assert (since + 7 * 3600) % 86400 == 0  # midnight UTC+7
    since, bucket = feed_window(1, NOW)
    assert bucket == 3600 and NOW - since < 24 * 3600


# The state


class FakeVM(VictoriaMetrics):
    """Answers each query by the first matching substring."""

    def __init__(self, instant: dict[str, list[tuple[dict[str, str], float]]]) -> None:
        super().__init__("http://vm.invalid")
        self.answers = instant

    def instant(self, query: str) -> list[tuple[dict[str, str], float]]:
        for key, rows in self.answers.items():
            if key in query:
                return rows
        return []

    def series(
        self, query: str, *, hours: float = 24, step_s: int = 600, now: float | None = None
    ) -> list[tuple[dict[str, str], list[tuple[float, float]]]]:
        if "probe_success" in query:  # an outage at NOW - 600
            return [({"app": "framed"}, [(NOW - 1200, 1.0), (NOW - 600, 0.0), (NOW, 1.0)])]
        return [({}, [(NOW - 600, 0.5), (NOW, 0.6)])]


def healthy_vm() -> FakeVM:
    app = {"app": "framed", "instance": "https://framed.example/"}
    # Most specific first: the first key found in the query answers it.
    return FakeVM(
        {
            "[24h]": [({"app": "framed"}, 1.0)],
            "[28d]": [({"app": "framed"}, 0.999)],
            "probe_success{": [(app, 1.0)],
            "probe_http_status_code": [(app, 200.0)],
            "probe_duration_seconds{": [(app, 0.21)],
            "probe_ssl_earliest_cert_expiry": [(app, 60.0)],
            "app_version_commits_behind[1h]": [({"app": "framed"}, 3.0)],
            "tlast_over_time(host_load1": [({}, 10.0)],
            'up{job="blackbox"}': [({}, 1.0)],
            "tlast_over_time({": [({}, 300.0)],
            "host_memory_total_bytes": [({}, 8e9)],
            "host_memory_available_bytes": [({}, 6e9)],
            "host_cgroup_memory_current_bytes": [
                ({"cgroup": f"system.slice/docker-{CONTAINER_ID}.scope"}, 5e7)
            ],
            "rate(host_cgroup_cpu": [
                ({"cgroup": f"system.slice/docker-{CONTAINER_ID}.scope"}, 0.02)
            ],
        }
    )


def host_report(tmp_path: Path, **changes: Any) -> None:
    report: dict[str, Any] = {
        "generated_at": NOW - 30,
        "cpus": 2,
        "containers": [
            {
                "id": CONTAINER_ID,
                "name": "framed-1",
                "project": "framed",
                "state": "running",
                "health": "healthy",
            },
        ],
        "units": [{"unit": "docker", "active": "active"}],
        "failed_units": [],
        **changes,
    }
    (tmp_path / "host.json").write_text(json.dumps(report))


def always_reachable(_url: str) -> bool:
    return True


HEARTBEAT = {
    "fingerprint": "hb",
    "labels": {"alertname": "FernHeartbeat", "severity": "heartbeat"},
    "startsAt": "",
    "muted": False,
}


@pytest.fixture
def quiet_stack(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Alertmanager with nothing firing but Fern's heartbeat, as when healthy."""
    alerts: list[dict[str, Any]] = [dict(HEARTBEAT)]

    def active_alerts(_url: str) -> list[dict[str, Any]]:
        return alerts

    monkeypatch.setattr(sources, "active_alerts", active_alerts)
    monkeypatch.setattr(sources, "reachable", always_reachable)
    return alerts


def test_a_healthy_stack_is_ok(tmp_path: Path, quiet_stack: list[dict[str, Any]]) -> None:
    host_report(tmp_path)
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    assert s["overall"] == "ok", s["pipeline"]
    [app] = s["apps"]
    assert app["up"] and app["commits_behind"] == 3 and app["outages_24h"] == [NOW - 600]
    assert app["budget_left"] == pytest.approx(0.8)  # 0.1% errors of a 0.5% budget
    [c] = s["containers"]
    assert (c["name"], c["memory"], c["cpu"]) == ("framed-1", 5e7, 0.02)


def test_a_paging_alert_is_critical_and_an_event_is_not_firing(
    tmp_path: Path, quiet_stack: list[dict[str, Any]]
) -> None:
    host_report(tmp_path)
    page = {
        "fingerprint": "1",
        "labels": {"alertname": "AppDown", "severity": "page"},
        "startsAt": "",
        "muted": False,
    }
    event = {
        "fingerprint": "2",
        "labels": {"alertname": "SSHLogin", "event_id": "e"},
        "startsAt": "",
        "muted": False,
    }
    quiet_stack.extend([page, event])
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    assert s["overall"] == "critical"
    assert [a["fingerprint"] for a in s["firing"]] == ["1"]
    assert [a["fingerprint"] for a in s["events"]] == ["2"]


def test_the_heartbeat_is_a_check_not_an_alert(
    tmp_path: Path, quiet_stack: list[dict[str, Any]]
) -> None:
    host_report(tmp_path)
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    assert s["firing"] == [] and s["events"] == []
    beat = next(p for p in s["pipeline"] if p["name"] == "Heartbeat")
    assert beat["ok"] and s["overall"] == "ok"


@pytest.mark.parametrize("muted", [True, None])
def test_a_muted_or_missing_heartbeat_is_red(
    tmp_path: Path, quiet_stack: list[dict[str, Any]], muted: bool | None
) -> None:
    # Muted: someone silenced it, and the outside check will page soon.
    # Missing: vmalert isn't sending it, and the same.
    host_report(tmp_path)
    if muted:
        quiet_stack[0]["muted"] = True
    else:
        quiet_stack.clear()
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    beat = next(p for p in s["pipeline"] if p["name"] == "Heartbeat")
    assert not beat["ok"] and s["overall"] == "critical"


def test_a_silenced_page_does_not_make_it_critical(
    tmp_path: Path, quiet_stack: list[dict[str, Any]]
) -> None:
    host_report(tmp_path)
    quiet_stack.append(
        {"fingerprint": "1", "labels": {"severity": "page"}, "startsAt": "", "muted": True}
    )
    assert state.build(settings(tmp_path), healthy_vm(), now=NOW)["overall"] == "ok"


def test_a_stopped_container_or_failed_unit_needs_a_look(
    tmp_path: Path, quiet_stack: list[dict[str, Any]]
) -> None:
    host_report(
        tmp_path,
        containers=[
            {
                "id": "b" * 64,
                "name": "migrate",
                "state": "exited",
                "exit_code": 0,
                "restart_policy": "no",
            },
            {
                "id": "c" * 64,
                "name": "web",
                "state": "exited",
                "exit_code": 0,
                "restart_policy": "always",
            },
            {
                "id": "d" * 64,
                "name": "job",
                "state": "exited",
                "exit_code": 1,
                "restart_policy": "no",
            },
        ],
        failed_units=["backup.service"],
    )
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    assert s["overall"] == "warning"
    assert s["notes"] == [
        "Container web is exited (exit code 0)",
        "Container job is exited (exit code 1)",
        "systemd unit backup.service has failed",
    ]
    assert [c["name"] for c in s["containers"][:2]] == ["web", "job"]  # problems first
    assert [c["attention"] for c in s["containers"][:2]] == [True, True]
    assert not next(c for c in s["containers"] if c["name"] == "migrate")["attention"]


def test_a_stale_host_report_shows_in_the_pipeline(
    tmp_path: Path, quiet_stack: list[dict[str, Any]]
) -> None:
    host_report(tmp_path, generated_at=NOW - 3600)
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    collector = next(p for p in s["pipeline"] if p["name"] == "Host collector")
    assert not collector["ok"] and s["overall"] == "critical"


def test_an_unreachable_source_is_reported_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(_url: str) -> list[dict[str, Any]]:
        raise sources.SourceError("alertmanager:9093: URLError")

    monkeypatch.setattr(sources, "active_alerts", down)
    monkeypatch.setattr(sources, "reachable", always_reachable)
    s = state.build(settings(tmp_path), healthy_vm(), now=NOW)
    assert s["errors"]["alerts"] == "alertmanager:9093: URLError"
    assert s["apps"]  # the rest still shows


# The host collector


def test_the_collector_copies_no_environment_or_mounts() -> None:
    inspected = {
        "Id": CONTAINER_ID,
        "Name": "/framed-1",
        "RestartCount": 2,
        "Config": {
            "Image": "framed:local@sha256:abc",
            "Env": ["DATABASE_URL=postgres://user:hunter2@db/app"],
            "Labels": {"com.docker.compose.project": "framed"},
        },
        "Mounts": [{"Source": "/home/secret"}],
        "State": {
            "Status": "running",
            "Health": {"Status": "healthy"},
            "StartedAt": "2026-12-04T00:00:00Z",
        },
        "HostConfig": {"Memory": 268435456, "RestartPolicy": {"Name": "no"}},
    }
    out = collect_host.container(inspected)
    assert "hunter2" not in json.dumps(out) and "/home/secret" not in json.dumps(out)
    assert out == {
        "id": CONTAINER_ID,
        "name": "framed-1",
        "image": "framed:local",
        "project": "framed",
        "state": "running",
        "health": "healthy",
        "started_at": "2026-12-04T00:00:00Z",
        "exit_code": None,
        "restarts": 2,
        "restart_policy": "no",
        "memory_limit": 268435456,
    }


# HTTP


class FakeGate(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200 if self.headers.get("Cookie") == "gate=ok" else 401)
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        pass


def serve(handler: type[BaseHTTPRequestHandler]) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def servers(tmp_path: Path) -> Iterator[tuple[int, int, App]]:
    gate = serve(FakeGate)
    app = App(
        settings(tmp_path, f"http://127.0.0.1:{gate.server_port}/_gate/verify"),
        Store(tmp_path / "d.db"),
    )
    app.files = {"/": (b"<!doctype html>", "text/html; charset=utf-8", "no-store")}
    Handler.app = app
    ui, hook = serve(UIHandler), serve(HookHandler)
    yield ui.server_port, hook.server_port, app
    for s in (gate, ui, hook):
        s.shutdown()


def call(
    port: int, method: str, path: str, body: bytes = b"", cookie: str = ""
) -> http.client.HTTPResponse:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path, body=body or None, headers={"Cookie": cookie} if cookie else {})
    resp = conn.getresponse()
    resp.read()
    return resp


def test_the_page_needs_the_gate(servers: tuple[int, int, App]) -> None:
    ui, _, _ = servers
    assert call(ui, "GET", "/").status == 401
    assert call(ui, "GET", "/api/feed", cookie="gate=stolen").status == 401
    assert call(ui, "GET", "/", cookie="gate=ok").status == 200
    assert call(ui, "GET", "/healthz").status == 200


def test_the_page_lets_sign_out_pass_the_gate(servers: tuple[int, int, App]) -> None:
    # Sign out posts from this page to the gate, which refuses "Origin: null":
    # what browsers send under a stricter referrer policy.
    ui, _, _ = servers
    resp = call(ui, "GET", "/", cookie="gate=ok")
    assert resp.getheader("Referrer-Policy") == "same-origin"


def test_traffic_needs_the_gate_and_answers_json(servers: tuple[int, int, App]) -> None:
    ui, _, _ = servers
    assert call(ui, "GET", "/api/traffic?range=24h").status == 401
    conn = http.client.HTTPConnection("127.0.0.1", ui, timeout=5)
    conn.request("GET", "/api/traffic?range=24h", headers={"Cookie": "gate=ok"})
    resp = conn.getresponse()
    body = json.loads(resp.read())
    assert resp.status == 200
    # No VictoriaMetrics in this test: the section says so instead of failing.
    assert body["range"] == "24h" and body["sites"] == [] and "error" in body


def test_only_built_files_are_served(servers: tuple[int, int, App]) -> None:
    ui, _, _ = servers
    for path in ("/../server.py", "/static/../server.py", "/assets/x.js", "/etc/passwd"):
        assert call(ui, "GET", path, cookie="gate=ok").status == 404


def test_the_webhook_stores_what_alertmanager_sends(servers: tuple[int, int, App]) -> None:
    ui, hook, _ = servers
    assert (
        call(hook, "POST", "/alertmanager", json.dumps(webhook(app="framed")).encode()).status
        == 200
    )
    assert call(hook, "POST", "/alertmanager", b"not json").status == 400
    assert call(hook, "POST", "/elsewhere", b"{}").status == 404
    conn = http.client.HTTPConnection("127.0.0.1", ui, timeout=5)
    conn.request("GET", "/api/feed?range=24h", headers={"Cookie": "gate=ok"})
    body = json.loads(conn.getresponse().read())
    assert [m["commonLabels"]["app"] for m in body["items"]] == ["framed"]
    assert body["n_buckets"] == 24 and sum(b["page"] for b in body["buckets"]) == 1


def test_fern_reads_the_state_on_the_webhook_port_without_a_cookie(
    servers: tuple[int, int, App], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, hook, app = servers
    monkeypatch.setattr(app, "state_json", lambda: b'{"overall": "ok"}')
    conn = http.client.HTTPConnection("127.0.0.1", hook, timeout=5)
    conn.request("GET", "/state")
    resp = conn.getresponse()
    assert resp.status == 200 and json.loads(resp.read()) == {"overall": "ok"}
    # Nothing else of the page's is served there: no feed, no traffic, no files.
    for path in ("/api/state", "/api/feed", "/api/traffic", "/"):
        assert call(hook, "GET", path).status == 404


def test_fern_reads_the_feed_on_the_webhook_port_and_pages_back(
    servers: tuple[int, int, App],
) -> None:
    _, hook, _ = servers
    for app in ("one", "two", "three"):
        call(hook, "POST", "/alertmanager", json.dumps(webhook(app=app)).encode())

    def get(path: str) -> dict[str, Any]:
        conn = http.client.HTTPConnection("127.0.0.1", hook, timeout=5)
        conn.request("GET", path)
        resp = conn.getresponse()
        assert resp.status == 200
        return json.loads(resp.read())

    newest = get("/feed")["items"]
    assert [m["commonLabels"]["app"] for m in newest] == ["three", "two", "one"]
    older = get(f"/feed?before={newest[0]['id']}")["items"]
    assert [m["commonLabels"]["app"] for m in older] == ["two", "one"]


def test_fern_reads_the_logins_on_the_webhook_port(servers: tuple[int, int, App]) -> None:
    _, hook, _ = servers
    for alertname in ("SSHLogin", "AppDown", "SudoCommand", "SudoAuthFailure"):
        call(hook, "POST", "/alertmanager", json.dumps(webhook(alertname=alertname)).encode())
    call(
        hook,
        "POST",
        "/alertmanager",
        json.dumps(webhook(alertname="SSHLogin", status="resolved")).encode(),
    )
    conn = http.client.HTTPConnection("127.0.0.1", hook, timeout=5)
    conn.request("GET", "/logins?range=7d")
    items = json.loads(conn.getresponse().read())["items"]
    assert [m["commonLabels"]["alertname"] for m in items] == [
        "SudoAuthFailure",
        "SudoCommand",
        "SSHLogin",
    ]


def test_fern_reads_the_traffic_on_the_webhook_port(
    servers: tuple[int, int, App], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, hook, app = servers

    def summary(range_name: str) -> bytes:
        return json.dumps({"range": range_name}).encode()

    def detail(site: str) -> bytes:
        return json.dumps({"asked": site}).encode()

    monkeypatch.setattr(app, "traffic_json", summary)
    monkeypatch.setattr(app, "site_traffic_json", detail)

    def get(path: str) -> Any:
        conn = http.client.HTTPConnection("127.0.0.1", hook, timeout=5)
        conn.request("GET", path)
        return json.loads(conn.getresponse().read())

    assert get("/traffic") == {"range": "24h"}
    assert get("/traffic?site=shop.example.org") == {"asked": "shop.example.org"}


def test_the_webhook_is_not_on_the_page_port(servers: tuple[int, int, App]) -> None:
    ui, _, _ = servers
    assert (
        call(ui, "POST", "/alertmanager", json.dumps(webhook()).encode(), cookie="gate=ok").status
        == 501
    )


def test_the_page_may_load_only_its_own_scripts_styles_and_fonts() -> None:
    csp = dict(
        part.strip().split(" ", 1)
        for part in SECURITY_HEADERS["Content-Security-Policy"].split(";")
    )
    assert csp["default-src"] == "'none'"
    assert csp["script-src"] == csp["style-src"] == csp["font-src"] == "'self'"


def test_the_built_font_is_served_as_a_font() -> None:
    assert CONTENT_TYPES[".woff2"] == "font/woff2"
