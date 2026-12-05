"""Fern's answers to Arthur's commands (gate/bot.py, gate/replies.py): who
she answers, what she says, and what a button tap does. No network: a
Telegram that records, and a state and prober that answer from the test."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from gate import bot, replies
from gate.bot import MAX_AGE_S, Bot, BotConfig, Sources, parse_command
from gate.lookup import Probe, SourceDown, parse_probe
from gate.telegram import Buttons, Telegram, TelegramError, keyboard

WIB = timezone(timedelta(hours=7), "WIB")
CHAT = 424242
NOW = datetime(2026, 12, 5, 10, 0, tzinfo=WIB).timestamp()


def alert(name: str, severity: str = "page", muted: bool = False, **labels: str) -> dict[str, Any]:
    return {
        "fingerprint": name,
        "labels": {"alertname": name, "severity": severity, **labels},
        "summary": f"{name} summary <b>",
        "runbook": "https://example.org/runbooks/x.md",
        "startsAt": "2026-12-05T01:50:00.123456789Z",
        "muted": muted,
    }


def app(name: str, up: bool = True) -> dict[str, Any]:
    return {"app": name, "instance": f"http://{name}:8080/health", "up": up}


def state(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "host_label": "test-host",
        "overall": "ok",
        "firing": [],
        "notes": [],
        "apps": [app("shop"), app("blog")],
        "host": {
            "memory_total": 1000,
            "memory_available": 400,
            "disk_used_ratio": 0.5,
            "load1": 0.42,
        },
        "server": {"cpus": 2},
        "pipeline": [{"name": "vmalert", "ok": True, "detail": ""}],
    }
    return {**base, **over}


class FakeTelegram(Telegram):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__("http://telegram.invalid", tmp_path)
        self.sent: list[tuple[str, Buttons]] = []
        self.edits: list[tuple[int, str, Buttons]] = []
        self.taps: list[str] = []
        self.commands: list[tuple[str, str]] = []
        self.inbox: list[dict[str, Any]] = []
        self.offsets: list[int] = []
        self.failing = False

    def chat_id(self) -> str:
        return str(CHAT)

    def send(self, html: str, *, silent: bool = True, buttons: Buttons | None = None) -> int:
        if self.failing:
            raise TelegramError("sendMessage failed: URLError")
        self.sent.append((html, buttons or []))
        return len(self.sent)

    def edit(self, message_id: int, html: str, buttons: Buttons | None = None) -> None:
        self.edits.append((message_id, html, buttons or []))

    def answer_tap(self, tap_id: str, note: str = "") -> None:
        self.taps.append(tap_id)

    def set_commands(self, commands: list[tuple[str, str]]) -> None:
        self.commands = commands

    def updates(self, offset: int, wait_s: int) -> list[dict[str, Any]]:
        if self.failing:
            raise TelegramError("getUpdates was refused")
        self.offsets.append(offset)
        found, self.inbox = self.inbox, []
        return found

    def texts(self) -> list[str]:
        return [t for t, _ in self.sent]


@dataclass
class FakeRotator:
    last: float | None = None
    works: bool = True
    ticks: int = 0

    def tick(self, now: float | None = None, *, force: bool = False) -> bool:
        assert force
        self.ticks += 1
        return self.works

    def last_rotated(self) -> float | None:
        return self.last


@dataclass
class World:
    """What the sources answer, changeable mid-test."""

    state: dict[str, Any] = field(default_factory=state)
    down: set[str] = field(default_factory=set[str])
    probed: list[str] = field(default_factory=list[str])
    broken: str = ""
    # The dashboard's copy of Fern's messages, newest first.
    messages: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    feed_asks: list[int] = field(default_factory=list[int])

    def read_state(self) -> dict[str, Any]:
        if self.broken == "state":
            raise SourceDown("the dashboard didn't answer (URLError)")
        return self.state

    def read_feed(self, before: int) -> list[dict[str, Any]]:
        if self.broken == "feed":
            raise SourceDown("the dashboard didn't answer (URLError)")
        self.feed_asks.append(before)
        rows = [m for m in self.messages if not before or m["id"] < before]
        return rows[:50]

    def probe(self, name: str, target: str) -> Probe:
        if self.broken == "probe":
            raise SourceDown("the prober didn't answer (TimeoutError)")
        assert target == f"http://{name}:8080/health"
        self.probed.append(name)
        up = name not in self.down
        return Probe(name, up, 200 if up else None, 0.123 if up else 5.0)


@dataclass
class Rig:
    bot: Bot
    tg: FakeTelegram
    rotator: FakeRotator
    world: World

    def say(self, text: str, *, sender: int = CHAT, chat: int = CHAT, age: float = 1) -> None:
        self.bot.handle(
            {
                "message": {
                    "message_id": 900,
                    "from": {"id": sender},
                    "chat": {"id": chat},
                    "date": int(NOW - age),
                    "text": text,
                }
            }
        )

    def tap(self, tag: str, *, message_id: int = 7, age: float = 1, sender: int = CHAT) -> None:
        self.bot.handle(
            {
                "callback_query": {
                    "id": f"tap-{tag}",
                    "from": {"id": sender},
                    "data": tag,
                    "message": {
                        "message_id": message_id,
                        "chat": {"id": CHAT},
                        "date": int(NOW - age),
                    },
                }
            }
        )


@pytest.fixture
def rig(tmp_path: Path) -> Rig:
    tg, rotator, world = FakeTelegram(tmp_path), FakeRotator(), World()
    b = Bot(
        tg,
        rotator,
        Sources(state=world.read_state, probe=world.probe, feed=world.read_feed),
        BotConfig(
            tz=WIB,
            owner_id="",
            login_every_s=600,
            alive_file=tmp_path / "alive",
            clock=lambda: NOW,
            sleep=lambda s: None,
        ),
    )
    return Rig(b, tg, rotator, world)


# ---- Who and when ----


def test_only_arthur_in_his_chat_gets_an_answer(rig: Rig) -> None:
    rig.say("/status", sender=111)
    rig.say("/status", chat=111)
    rig.say("/status", sender=111, chat=111)
    rig.tap("check:shop", sender=111)
    assert rig.tg.sent == [] and rig.tg.edits == [] and rig.tg.taps == []
    rig.say("/status")
    assert len(rig.tg.sent) == 1


def test_a_set_owner_id_is_who_counts_in_a_group_chat(rig: Rig, tmp_path: Path) -> None:
    b = Bot(
        rig.tg,
        rig.rotator,
        Sources(state=rig.world.read_state, probe=rig.world.probe, feed=rig.world.read_feed),
        BotConfig(tz=WIB, owner_id="777", login_every_s=600, clock=lambda: NOW),
    )
    Rig(b, rig.tg, rig.rotator, rig.world).say("/help")
    assert rig.tg.sent == []
    Rig(b, rig.tg, rig.rotator, rig.world).say("/help", sender=777)
    assert len(rig.tg.sent) == 1


def test_a_message_older_than_two_minutes_is_skipped(rig: Rig) -> None:
    rig.say("/login", age=MAX_AGE_S + 1)
    rig.say("/status", age=3600)
    assert rig.tg.sent == []


def test_commands_are_read_with_or_without_the_bot_name() -> None:
    assert parse_command("/check@FernBot  Shop ") == ("check", "Shop")
    assert parse_command("/STATUS") == ("status", "")
    assert parse_command("hello") is None


# ---- /help ----


def test_help_lists_each_command_built_and_answers_anything_unknown(rig: Rig) -> None:
    rig.say("/help")
    rig.say("/nonsense")
    rig.say("hi Fern")
    help_text = rig.tg.texts()[0]
    assert rig.tg.texts() == [help_text] * 3
    for command, _ in replies.COMMANDS:
        assert command == "help" or f"/{command} " in help_text, command
    assert "/check list" in help_text and "<b>Something fired</b>" in help_text
    # Only what's built: step 3's and 4's commands aren't offered yet.
    assert "/traffic" not in help_text and "/silence" not in help_text


def test_the_command_menu_is_set_on_start_and_a_refusal_is_not_fatal(rig: Rig) -> None:
    rig.bot.start()
    assert [c for c, _ in rig.tg.commands] == [
        "status", "ping", "alerts", "feed", "apps", "check", "server", "containers", "login", "help"
    ]  # fmt: skip
    assert all(len(d) <= 256 for _, d in rig.tg.commands)

    class Refusing(FakeTelegram):
        def set_commands(self, commands: list[tuple[str, str]]) -> None:
            raise TelegramError("setMyCommands was refused")

    Bot(
        Refusing(Path()),
        rig.rotator,
        Sources(state=rig.world.read_state, probe=rig.world.probe, feed=rig.world.read_feed),
        BotConfig(tz=WIB, owner_id="", login_every_s=0),
    ).start()


# ---- /status ----


def test_status_all_normal(rig: Rig) -> None:
    rig.say("/status")
    text, buttons = rig.tg.sent[0]
    assert text.splitlines() == [
        "🟢 <b>All systems normal</b> · test-host",
        "Apps: 2 of 2 up",
        "Memory 60% · Disk 50% · Load 0.42 (2 CPUs)",
        "Paging 0 · To look at 0 · Muted 0",
    ]
    assert buttons == [
        [("Alerts", "alerts"), ("Apps", "apps"), ("Server", "server")],
        [("Check apps", "check")],
    ]


def test_status_counts_as_the_page_does(rig: Rig) -> None:
    rig.world.state = state(
        overall="critical",
        firing=[
            alert("AppDown", app="shop"),
            alert("DiskAlmostFull", severity="ticket"),
            alert("SudoCommand", muted=True),
        ],
        notes=["vector restarted 3 times"],
        apps=[app("shop", up=False), app("blog")],
    )
    rig.say("/status")
    lines = rig.tg.texts()[0].splitlines()
    assert lines[0] == "🔴 <b>1 alert paging</b> · test-host"
    assert lines[1] == "Apps: 1 of 2 up · down: shop"
    assert lines[3] == "Paging 1 · To look at 2 · Muted 1"


def test_the_headline_names_a_broken_monitoring_part() -> None:
    s = state(overall="critical", pipeline=[{"name": "vmalert", "ok": False, "detail": ""}])
    assert replies.headline(s) == "Monitoring problem: vmalert"
    assert replies.headline(state(overall="warning", notes=["x"])) == "1 thing to look at"


def test_status_says_so_when_the_dashboard_is_down(rig: Rig) -> None:
    rig.world.broken = "state"
    rig.say("/status")
    assert rig.tg.sent == [
        (
            "I can't tell right now: the dashboard didn't answer (URLError). Try again in a minute.",
            [],
        )
    ]


def test_status_without_figures_yet(rig: Rig) -> None:
    rig.world.state = state(apps=[], host={}, server={})
    rig.say("/status")
    lines = rig.tg.texts()[0].splitlines()
    assert lines[1:3] == ["Apps: none probed yet", "Host: no figures yet"]


# ---- /alerts ----


def test_alerts_when_quiet(rig: Rig) -> None:
    rig.say("/alerts")
    assert rig.tg.texts() == ["Nothing is firing. All quiet~"]


def test_alerts_lists_paging_first_and_muted_last_in_wib(rig: Rig) -> None:
    rig.world.state = state(
        firing=[
            alert("SudoCommand", muted=True, user="ana"),
            alert("DiskAlmostFull", severity="ticket"),
            alert("AppDown", app="shop"),
            alert("SSHLoginNewIP", user="ana", source="203.0.113.7"),
        ],
        notes=["vector restarted <3 times"],
    )
    rig.say("/alerts")
    text = rig.tg.texts()[0]
    heads = [line for line in text.splitlines() if line and line[0] in "🔴🟡"]
    assert heads == [
        "🔴 <b>App Down</b> · shop · since Dec 5 08:50",
        "🔴 <b>SSH Login New IP</b> · user ana · from 203.0.113.7 · since Dec 5 08:50",
        "🟡 <b>Disk Almost Full</b> · since Dec 5 08:50",
        "🔴 <b>Sudo Command</b> · user ana · since Dec 5 08:50 · muted",
    ]
    assert text.startswith("<b>Firing now</b> · 3 live, 1 muted")
    assert "<blockquote>AppDown summary &lt;b&gt;</blockquote>" in text
    assert '📖 <a href="https://example.org/runbooks/x.md">Runbook</a>' in text
    assert "• vector restarted &lt;3 times" in text


def test_an_alert_runbook_that_is_not_https_is_left_out() -> None:
    a = alert("AppDown")
    a["runbook"] = "javascript:alert(1)"
    assert "Runbook" not in replies.alerts(state(firing=[a]), WIB)


def test_an_odd_time_is_shown_as_it_came() -> None:
    assert replies.when("soon", WIB) == "soon"
    assert replies.when("2026-12-05T00:00:00Z", UTC) == "Dec 5 00:00"


# ---- /check ----


def test_check_offers_a_button_per_app_and_all(rig: Rig) -> None:
    rig.say("/check")
    text, buttons = rig.tg.sent[0]
    assert text == "Which app should I check?"
    assert buttons == [[("blog", "check:blog"), ("shop", "check:shop")], [("All", "check:*")]]
    assert rig.world.probed == []


def test_check_list_and_an_unknown_name(rig: Rig) -> None:
    rig.say("/check list")
    rig.say("/check nope<")
    assert rig.tg.texts()[0] == "I can check:\nblog\nshop"
    assert rig.tg.texts()[1].startswith("I don't know an app called nope&lt;.")
    assert "blog\nshop" in rig.tg.texts()[1]


def test_check_one_app_by_name_probes_it_now(rig: Rig) -> None:
    rig.world.down = {"shop"}
    rig.say("/check SHOP")
    text, buttons = rig.tg.sent[0]
    assert text == "<b>Checked just now</b>\n❌ shop · down · no answer · 5.0 s"
    assert buttons == [[("Again", "check:shop")]]
    assert rig.world.probed == ["shop"]


def test_a_tap_probes_and_answers_in_place(rig: Rig) -> None:
    rig.tap("check:blog", message_id=31)
    assert rig.tg.taps == ["tap-check:blog"]
    assert rig.tg.sent == []
    assert rig.tg.edits == [
        (31, "<b>Checked just now</b>\n✅ blog · up · 200 · 123 ms", [[("Again", "check:blog")]])
    ]


def test_all_probes_every_app(rig: Rig) -> None:
    rig.tap("check:*")
    _, text, buttons = rig.tg.edits[0]
    assert text.splitlines()[1:] == ["✅ blog · up · 200 · 123 ms", "✅ shop · up · 200 · 123 ms"]
    assert buttons == [[("Again", "check:*")]]


def test_a_tap_for_an_app_removed_since_says_so(rig: Rig) -> None:
    rig.world.state = state(apps=[app("blog")])
    rig.tap("check:shop")
    assert rig.tg.edits[0][1].startswith("shop isn't probed any more.")
    assert rig.world.probed == []


def test_a_prober_that_does_not_answer(rig: Rig) -> None:
    rig.world.broken = "probe"
    rig.tap("check:shop")
    assert rig.tg.edits[0][1].startswith("I can't tell right now: the prober didn't answer")


def test_no_apps_probed_yet(rig: Rig) -> None:
    rig.world.state = state(apps=[])
    rig.say("/check")
    rig.tap("check:*")
    assert rig.tg.sent == [("No apps are probed yet: add them to deploy/targets/apps.yml.", [])]
    assert rig.tg.edits[0][1].startswith("No apps are probed yet")


def test_an_app_name_too_long_for_a_button_is_left_off_but_still_typed() -> None:
    long = "a" * 70
    _, buttons = replies.check_picker([long, "shop"])
    assert buttons == [[("shop", "check:shop")], [("All", "check:*")]]


def test_status_buttons_answer_as_the_commands(rig: Rig) -> None:
    for tag in ("alerts", "apps", "server", "check"):
        rig.tap(tag)
    texts = rig.tg.texts()
    assert texts[0] == "Nothing is firing. All quiet~"
    assert texts[1].startswith("<b>Apps</b>") and texts[2].startswith("<b>Server</b>")
    assert texts[3] == "Which app should I check?"
    assert rig.tg.edits == []


# ---- /login ----


def test_login_asks_first_and_rotates_on_yes(rig: Rig) -> None:
    rig.say("/login")
    assert rig.tg.sent == [(replies.LOGIN_CONFIRM, replies.LOGIN_BUTTONS)]
    assert rig.rotator.ticks == 0
    rig.tap("login:yes", message_id=1, age=30)
    assert rig.rotator.ticks == 1
    assert rig.tg.edits == [(1, replies.LOGIN_DONE, [])]


def test_login_cancel_changes_nothing(rig: Rig) -> None:
    rig.tap("login:no")
    assert rig.rotator.ticks == 0 and rig.tg.edits[0][1] == replies.LOGIN_CANCELLED


def test_the_login_button_expires_after_two_minutes(rig: Rig) -> None:
    rig.tap("login:yes", age=MAX_AGE_S + 1)
    assert rig.rotator.ticks == 0 and rig.tg.edits[0][1] == replies.LOGIN_EXPIRED


def test_login_at_most_once_every_ten_minutes(rig: Rig) -> None:
    rig.rotator.last = NOW - 4 * 60
    rig.say("/login")
    rig.tap("login:yes")
    assert rig.tg.texts()[0].startswith("A new login went out 4 minutes ago")
    assert rig.tg.sent[0][1] == []
    assert rig.tg.edits[0][1].startswith("A new login went out 4 minutes ago")
    assert rig.rotator.ticks == 0
    rig.rotator.last = NOW - 601
    rig.say("/login")
    assert rig.tg.sent[1] == (replies.LOGIN_CONFIRM, replies.LOGIN_BUTTONS)


def test_a_failed_login_send_keeps_the_old_one(rig: Rig) -> None:
    rig.rotator.works = False
    rig.tap("login:yes")
    assert rig.tg.edits[0][1] == replies.LOGIN_FAILED


def test_an_unknown_button_is_acknowledged_and_ignored(rig: Rig) -> None:
    rig.tap("silence:3")
    assert rig.tg.taps == ["tap-silence:3"] and rig.tg.edits == [] and rig.tg.sent == []


# ---- /ping ----


def test_ping_lists_each_part_and_how_old_the_host_metrics_are(rig: Rig) -> None:
    rig.world.state = state(
        pipeline=[
            {"name": "Alertmanager", "ok": True, "detail": "delivers alerts to Telegram"},
            {"name": "Heartbeat", "ok": False, "detail": "tells the outside check Fern is alive"},
        ],
        host={"metrics_age_s": 12},
    )
    rig.say("/ping")
    assert rig.tg.texts()[0].splitlines() == [
        "<b>Monitoring</b> · 1 of 2 parts well",
        "✅ Alertmanager · delivers alerts to Telegram",
        "❌ Heartbeat · tells the outside check Fern is alive",
        "Host metrics: 12 s ago",
    ]


def test_ping_when_all_is_well_and_no_metrics_yet(rig: Rig) -> None:
    rig.world.state = state(host={})
    rig.say("/ping")
    lines = rig.tg.texts()[0].splitlines()
    assert lines[0] == "<b>Monitoring</b> · All 1 parts well ~"
    assert lines[-1] == "Host metrics: never"


# ---- /apps ----


def test_apps_puts_the_down_ones_first_with_their_facts(rig: Rig) -> None:
    rig.world.state = state(
        apps=[
            {**app("shop"), "latency_s": 0.123, "uptime_24h": 0.9999, "cert_days": 45.7,
             "commits_behind": 0},
            {**app("blog", up=False), "status_code": 503, "uptime_24h": 0.971, "cert_days": 2,
             "commits_behind": 3},
            {**app("wiki"), "latency_s": 1.5, "version_unknown": "no version endpoint"},
            {**app("docs", up=False), "status_code": None},
        ]
    )  # fmt: skip
    rig.say("/apps")
    assert rig.tg.texts()[0].splitlines() == [
        "<b>Apps</b> · 2 of 4 up",
        "❌ <b>blog</b> · down · 503 · 24 h 97.10% ⚠️ · cert 2 d ⚠️ · 3 commits behind main",
        "❌ <b>docs</b> · down · no answer",
        "✅ <b>shop</b> · 123 ms · 24 h 99.99% · cert 45 d · on main",
        "✅ <b>wiki</b> · 1.5 s · version unknown",
    ]


def test_apps_with_none_probed(rig: Rig) -> None:
    rig.world.state = state(apps=[])
    rig.say("/apps")
    assert rig.tg.texts() == ["No apps are probed yet: add them to deploy/targets/apps.yml."]


# ---- /server ----

GIB = 1024**3


def test_server_reads_as_the_page_s_rings(rig: Rig) -> None:
    rig.world.state = state(
        host={
            "memory_total": 8 * GIB, "memory_available": 2 * GIB,
            "disk_total": 100 * GIB, "disk_used_ratio": 0.96,
            "load1": 2.5, "load5": 1.25,
            "swap_total": 2 * GIB, "swap_used": 512 * 1024**2,
            "oom_kills_24h": 1,
        },
        server={"cpus": 2, "uptime_s": 3 * 86400 + 4 * 3600, "reboot_required": True},
        failed_units=["backup.service"],
    )  # fmt: skip
    rig.say("/server")
    assert rig.tg.texts()[0].splitlines() == [
        "<b>Server</b> · test-host",
        "Memory 75% · 6.0 GiB of 8.0 GiB",
        "Disk 96% · very high · 96.0 GiB of 100 GiB",
        "Load 2.50 · 1.25 per CPU · high (2 CPUs) · 5 min 1.25",
        "Swap 25% · 512 MiB of 2.0 GiB",
        "Up 3 d 4 h · reboot needed ⚠️",
        "Out-of-memory kills in 24 h: 1",
        "Failed services: backup.service",
    ]


def test_server_without_swap_or_figures(rig: Rig) -> None:
    rig.world.state = state(
        host={"load1": 0.1}, server={"uptime_s": 125 * 60, "reboot_required": False}
    )
    rig.say("/server")
    assert rig.tg.texts()[0].splitlines() == [
        "<b>Server</b> · test-host",
        "Load 0.10",
        "Swap: none set up",
        "Up 2 h 5 min · no reboot needed",
    ]


# ---- /containers ----


def container(name: str, state_: str = "running", **more: Any) -> dict[str, Any]:
    return {"id": name, "name": name, "state": state_, "attention": False, **more}


def test_containers_lists_only_those_that_need_a_look(rig: Rig) -> None:
    rig.world.state = state(
        containers=[
            container("caddy"),
            container("vector", health="unhealthy", attention=True, restarts=1),
            container("worker", "exited", exit_code=1, restarts=3, attention=True),
            container("restarter", "restarting", attention=True),
            container("migrate", "exited", exit_code=0),
        ]
    )
    rig.say("/containers")
    assert rig.tg.texts()[0].splitlines() == [
        "<b>Containers</b> · 3 of 5 need a look",
        "❌ vector · unhealthy · 1 restart",
        "❌ worker · exited (exit code 1) · 3 restarts",
        "❌ restarter · restarting",
    ]


def test_containers_when_all_is_well_or_unknown(rig: Rig) -> None:
    rig.world.state = state(containers=[container("caddy"), container("migrate", "exited")])
    rig.say("/containers")
    rig.world.state = state(containers=[])
    rig.say("/containers")
    assert rig.tg.texts() == [
        "Nothing needs a look: 1 of 2 containers running ~",
        "I don't have the container list yet: the host collector hasn't reported (/ping).",
    ]


# ---- /feed ----


def message(
    i: int, status: str = "firing", severity: str = "page", **labels: str
) -> dict[str, Any]:
    return {
        "id": i,
        "received_at": NOW - (100 - i) * 60,
        "status": status,
        "commonLabels": {"alertname": "AppDown", "severity": severity, **labels},
        "alerts": [{"labels": {"alertname": "AppDown"}}],
    }


def test_feed_shows_the_last_five_with_a_button_for_more(rig: Rig) -> None:
    rig.world.messages = [message(i, app="shop") for i in range(12, 0, -1)]
    rig.say("/feed")
    text, buttons = rig.tg.sent[0]
    lines = text.splitlines()
    assert lines[0] == "<b>The last 5 messages I sent</b>"
    assert lines[1] == "🔴 Dec 5 08:32 · <b>App Down</b> · shop"
    assert len(lines) == 6
    assert buttons == [[("5 more", "feed:5:8")]]
    rig.tap("feed:5:8", message_id=1)
    _, older, more = rig.tg.edits[0]
    assert older.splitlines()[0] == "<b>The 5 messages before those</b>"
    assert "08:27" in older.splitlines()[1]
    assert more == [[("5 more", "feed:5:3")]]
    rig.tap("feed:5:3", message_id=1)
    _, last, none = rig.tg.edits[1]
    assert len(last.splitlines()) == 3 and none == []
    assert rig.world.feed_asks == [0, 8, 3]


def test_feed_kinds_and_counts(rig: Rig) -> None:
    rig.world.messages = [
        message(3, status="resolved", app="shop"),
        {**message(2, severity="ticket", user="ana"), "alerts": [{}, {}]},
        {**message(1), "commonLabels": {}, "alerts": [{"labels": {"alertname": "SudoCommand"}}]},
    ]
    rig.say("/feed 10")
    text, buttons = rig.tg.sent[0]
    assert text.splitlines()[1:] == [
        "✅ Dec 5 08:23 · <b>App Down</b> resolved · shop",
        "🟡 Dec 5 08:22 · <b>App Down</b> · user ana · 2 alerts",
        "🟡 Dec 5 08:21 · <b>Sudo Command</b>",
    ]
    assert buttons == []


def test_feed_count_defaults_and_caps() -> None:
    assert replies.feed_count("") == 5
    assert replies.feed_count("lots") == 5
    assert replies.feed_count("0") == 5
    assert replies.feed_count("3") == 3
    assert replies.feed_count("500") == 20


def test_feed_empty_and_a_dashboard_that_does_not_answer(rig: Rig) -> None:
    rig.say("/feed")
    rig.tap("feed:x:y")
    rig.world.broken = "feed"
    rig.say("/feed")
    assert rig.tg.texts()[0] == "No messages in the last 30 days."
    assert rig.tg.edits[0][1] == "Nothing older: that's the last 30 days."
    assert rig.tg.texts()[1].startswith("I can't tell right now: the dashboard didn't answer")


def test_a_long_answer_is_cut_at_a_line_within_telegram_s_limit(rig: Rig) -> None:
    rig.world.state = state(firing=[alert(f"Alert{i}", app="x" * 40) for i in range(60)])
    rig.say("/alerts")
    text = rig.tg.texts()[0]
    assert len(text) <= 4096
    assert text.endswith("\n… and more on the dashboard")
    assert text.count("<blockquote>") == text.count("</blockquote>")


# ---- The loop ----


def test_polling_moves_the_offset_on_and_touches_the_alive_file(rig: Rig, tmp_path: Path) -> None:
    rig.tg.inbox = [
        {"update_id": 41, "message": {"from": {"id": CHAT}, "chat": {"id": CHAT},
                                      "date": int(NOW), "text": "/help"}},
        {"update_id": 42, "edited_message": {}},
    ]  # fmt: skip
    assert rig.bot.poll_once(0)
    assert rig.bot.poll_once(0)
    assert rig.tg.offsets == [0, 43]
    assert len(rig.tg.sent) == 1
    assert bot.alive(tmp_path / "alive")
    assert not bot.alive(tmp_path / "alive", now=NOW + 10**9)
    assert not bot.alive(tmp_path / "missing")


def test_telegram_down_is_reported_to_the_loop_and_a_failed_reply_is_not(rig: Rig) -> None:
    rig.tg.failing = True
    assert not rig.bot.poll_once(0)

    class Refusing(FakeTelegram):
        def send(self, html: str, *, silent: bool = True, buttons: Buttons | None = None) -> int:
            raise TelegramError("sendMessage was refused")

    tg = Refusing(Path())
    tg.inbox = [
        {"update_id": 1, "message": {"from": {"id": CHAT}, "chat": {"id": CHAT},
                                     "date": int(NOW), "text": "/help"}},
    ]  # fmt: skip
    b = Bot(
        tg,
        rig.rotator,
        Sources(state=rig.world.read_state, probe=rig.world.probe, feed=rig.world.read_feed),
        BotConfig(tz=WIB, owner_id="", login_every_s=0, clock=lambda: NOW),
    )
    assert b.poll_once(0)
    assert tg.offsets == [0]


# ---- The parts underneath ----


def test_a_blackbox_answer_is_read() -> None:
    text = (
        "# HELP probe_success Displays whether or not the probe was a success\n"
        "probe_success 1\n"
        "probe_http_status_code 204\n"
        "probe_duration_seconds 0.0421\n"
        'probe_http_version{x="a b"} 1.1\n'
        "garbage\n"
    )
    assert parse_probe("shop", text) == Probe("shop", True, 204, 0.0421)
    assert parse_probe("shop", "probe_success 0\nprobe_http_status_code 0\n") == Probe(
        "shop", False, None, None
    )


def test_buttons_become_telegram_s_inline_keyboard() -> None:
    assert keyboard([[("Again", "check:shop")]]) == {
        "inline_keyboard": [[{"text": "Again", "callback_data": "check:shop"}]]
    }


def test_the_loop_backs_off_while_telegram_is_down_and_resets_after(rig: Rig) -> None:
    waits: list[float] = []

    class Stop(Exception):
        pass

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 6:
            raise Stop

    rig.tg.failing = True
    b = Bot(
        rig.tg,
        rig.rotator,
        Sources(state=rig.world.read_state, probe=rig.world.probe, feed=rig.world.read_feed),
        BotConfig(tz=WIB, owner_id="", login_every_s=0, clock=lambda: NOW, sleep=sleep),
    )
    with pytest.raises(Stop):
        b.run_forever()
    assert waits == [5, 10, 20, 40, 60, 60]
