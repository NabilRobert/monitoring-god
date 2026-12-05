"""Fern's answers to Arthur's commands (gate/bot.py, gate/replies.py): who
she answers, what she says, and what a button tap does. No network: a
Telegram that records, and a state and prober that answer from the test."""

import io
import json
import threading
import time
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta, timezone
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

from gate import bot, config, replies, silences, transcript
from gate.bot import MAX_AGE_S, Bot, BotConfig, Sources, parse_command
from gate.lookup import Probe, SourceDown, parse_probe
from gate.silences import Request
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

    def send(
        self,
        html: str,
        *,
        silent: bool = True,
        buttons: Buttons | None = None,
        shown: str | None = None,
    ) -> int:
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
    # The 24 h traffic summary, each site's detail, and the login messages.
    traffic: dict[str, Any] = field(default_factory=dict[str, Any])
    details: dict[str, dict[str, Any]] = field(default_factory=dict[str, dict[str, Any]])
    login_items: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    asked: list[str] = field(default_factory=list[str])
    # Alertmanager's silences, and the alert names the rules define.
    am: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    names: set[str] = field(
        default_factory=lambda: {"AppDown", "SudoCommand", "SSHLogin", "FernHeartbeat"}
    )

    def sources(self) -> Sources:
        return Sources(
            state=self.read_state,
            probe=self.probe,
            feed=self.read_feed,
            traffic=self.read_traffic,
            logins=self.read_logins,
            silences=self.read_silences,
            silence=self.add_silence,
            unsilence=self.expire,
            alert_names=self.read_names,
        )

    def _am(self) -> None:
        if self.broken == "am":
            raise SourceDown("Alertmanager didn't answer (URLError)")

    def read_silences(self) -> list[dict[str, Any]]:
        self._am()
        return [dict(x) for x in self.am]

    def add_silence(self, r: Request, now: float) -> float:
        self._am()
        until = now + r.seconds
        self.am.append(
            silence_row(f"new{len(self.am)}", r.alert, until, comment=r.why, by="Fern (Telegram)")
        )
        return until

    def expire(self, silence_id: str) -> None:
        self._am()
        for x in self.am:
            if x["id"] == silence_id:
                x["status"] = {"state": "expired"}

    def read_names(self) -> set[str]:
        if self.broken == "vmalert":
            raise SourceDown("vmalert didn't answer (URLError)")
        return self.names

    def read_traffic(self, site: str) -> dict[str, Any]:
        if self.broken == "traffic":
            raise SourceDown("the dashboard didn't answer (URLError)")
        self.asked.append(f"traffic:{site}")
        return self.details.get(site, {"site": None}) if site else self.traffic

    def read_logins(self, range_name: str) -> list[dict[str, Any]]:
        self.asked.append(f"logins:{range_name}")
        return self.login_items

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


class Notes:
    """The dashboard's copy of the chat, kept in a list (gate/transcript.py)."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def record(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["type"] == kind]


@dataclass
class Rig:
    bot: Bot
    tg: FakeTelegram
    rotator: FakeRotator
    world: World
    notes: Notes = field(default_factory=Notes)

    def bot_pending(self) -> dict[int, Any]:
        return self.bot._pending  # pyright: ignore[reportPrivateUsage]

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
    tg, rotator, world, notes = FakeTelegram(tmp_path), FakeRotator(), World(), Notes()
    b = Bot(
        tg,
        rotator,
        world.sources(),
        BotConfig(
            tz=WIB,
            owner_id="",
            login_every_s=600,
            alive_file=tmp_path / "alive",
            clock=lambda: NOW,
            sleep=lambda s: None,
            notes=notes,
        ),
    )
    return Rig(b, tg, rotator, world, notes)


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
        rig.world.sources(),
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
    # Every step is built: each group of the plan is there.
    assert "<b>Visitors</b>" in help_text and "<b>Quiet</b>" in help_text


def test_the_command_menu_is_set_on_start_and_a_refusal_is_not_fatal(rig: Rig) -> None:
    rig.bot.start()
    assert [c for c, _ in rig.tg.commands] == [
        "status", "ping", "alerts", "feed", "apps", "check", "server", "containers", "traffic",
        "logins", "login", "silence", "silences", "unsilence", "help"
    ]  # fmt: skip
    assert all(len(d) <= 256 for _, d in rig.tg.commands)

    class Refusing(FakeTelegram):
        def set_commands(self, commands: list[tuple[str, str]]) -> None:
            raise TelegramError("setMyCommands was refused")

    Bot(
        Refusing(Path()),
        rig.rotator,
        rig.world.sources(),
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
    rig.tap("nonsense:3")
    assert rig.tg.taps == ["tap-nonsense:3"] and rig.tg.edits == [] and rig.tg.sent == []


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


# ---- /traffic ----

SHOP, BLOG = "shop.example.org", "blog.example.org"


def site_row(name: str, views: int, visitors: float, **more: Any) -> dict[str, Any]:
    return {"site": name, "views": views, "visitors_per_day": visitors, **more}


def traffic_world(rig: Rig) -> None:
    rig.world.traffic = {
        "range": "24h",
        "sites": [site_row(SHOP, 1234, 210.4), site_row(BLOG, 1, 1.0)],
        "countries": [
            {"country": "ID", "views": 800},
            {"country": "T1", "views": 30},
            {"country": "XX", "views": 9},
            {"country": "SG", "views": 2},
        ],
    }
    rig.world.details[SHOP] = {
        "site": site_row(SHOP, 1234, 210.4, error_ratio=0.0042, p95_s=0.85),
        "top_pages": [{"path": "/", "views": 600}, {"path": "/cart<", "views": 50}],
        "countries": [{"country": "ID", "views": 800}],
    }


def test_traffic_shows_each_site_and_the_top_countries_with_a_button_each(rig: Rig) -> None:
    traffic_world(rig)
    rig.say("/traffic")
    text, buttons = rig.tg.sent[0]
    assert text.splitlines() == [
        "<b>Visitors, last 24 h</b>",
        "shop.example.org · 1,234 views · 210 visitors",
        "blog.example.org · 1 view · 1 visitor",
        "Top countries: 🇮🇩 ID 800 · Tor 30 · Unknown 9",
    ]
    assert buttons == [[(SHOP, f"traffic:{SHOP}"), (BLOG, f"traffic:{BLOG}")]]


def test_traffic_for_one_site_by_its_first_name(rig: Rig) -> None:
    traffic_world(rig)
    rig.say("/traffic SHOP")
    assert rig.tg.texts()[0].splitlines() == [
        "<b>shop.example.org</b> · last 24 h",
        "Page views 1,234 · visitors 210",
        "Server errors 0.4% · slowest 5% over 850 ms",
        "Top pages: / 600 · /cart&lt; 50",
        "Top countries: 🇮🇩 ID 800",
    ]
    assert rig.world.asked == ["traffic:", f"traffic:{SHOP}"]


def test_a_site_button_answers_in_a_new_message(rig: Rig) -> None:
    traffic_world(rig)
    rig.tap(f"traffic:{SHOP}")
    assert rig.tg.edits == []
    assert rig.tg.texts()[0].startswith("<b>shop.example.org</b> · last 24 h")


def test_traffic_list_unknown_and_ambiguous_names(rig: Rig) -> None:
    traffic_world(rig)
    rig.world.traffic["sites"].append(site_row("shop.example.net", 3, 1))
    rig.say("/traffic list")
    rig.say("/traffic wiki")
    rig.say("/traffic shop")
    rig.say("/traffic shop.example.net")
    texts = rig.tg.texts()
    assert texts[0] == "I count:\nshop.example.org\nblog.example.org\nshop.example.net"
    assert texts[1].startswith("I don't count a site called wiki.\n\nI count:")
    assert texts[2] == (
        "More than one site starts with shop: shop.example.org, shop.example.net. Say which."
    )
    # The full name settles it.
    assert rig.world.asked[-1] == "traffic:shop.example.net"


def test_traffic_with_nothing_counted_or_the_metrics_down(rig: Rig) -> None:
    rig.world.traffic = {"sites": [], "countries": []}
    rig.say("/traffic")
    rig.world.traffic = {"sites": [], "error": "VictoriaMetrics didn't answer"}
    rig.say("/traffic")
    rig.world.broken = "traffic"
    rig.say("/traffic")
    texts = rig.tg.texts()
    assert texts[0] == "No traffic counted in the last 24 h."
    assert (
        texts[1] == "I can't tell right now: the traffic counts didn't load. Try again in a minute."
    )
    assert texts[2].startswith("I can't tell right now: the dashboard didn't answer")


def test_a_site_that_vanished_between_the_two_asks(rig: Rig) -> None:
    traffic_world(rig)
    del rig.world.details[SHOP]
    rig.say("/traffic shop")
    assert rig.tg.texts()[0].startswith("I can't tell right now: the traffic counts")


def test_countries_read_as_flags_or_words() -> None:
    assert replies.country("id") == "🇮🇩 ID"
    assert [replies.country(c) for c in ("T1", "XX", "", "1A", "ABC")] == [
        "Tor", "Unknown", "Unknown", "Unknown", "Unknown"
    ]  # fmt: skip


# ---- /logins ----


def login_alert(
    name: str, summary: str, starts: str, event: str = "", status: str = "firing"
) -> dict[str, Any]:
    labels = {"alertname": name, **({"event_id": event} if event else {})}
    return {
        "status": status,
        "labels": labels,
        "annotations": {"summary": summary},
        "startsAt": starts,
    }


def test_logins_lists_each_event_once_newest_first(rig: Rig) -> None:
    ssh = login_alert(
        "SSHLogin", "SSH login: deploy (publickey) from 203.0.113.7", "2026-12-05T01:50:00Z", "e1"
    )
    sudo = login_alert(
        "SudoCommand", "sudo: arthur ran as root: apt <upgrade>", "2026-12-05T02:10:00Z", "e2"
    )
    refused = login_alert("SudoAuthFailure", "sudo refused for mallory", "2026-12-05T02:20:00Z")
    rig.world.login_items = [
        {"id": 3, "alerts": [refused, login_alert("AppDown", "x", "2026-12-05T02:30:00Z")]},
        {"id": 2, "alerts": [sudo, {**ssh, "status": "resolved"}]},
        {"id": 1, "alerts": [ssh]},
        {"id": 0, "alerts": [ssh]},  # the same event, repeated
    ]  # fmt: skip
    rig.say("/logins")
    text, buttons = rig.tg.sent[0]
    assert text.splitlines() == [
        "<b>Logins and sudo, last 24 h</b> · 3",
        "⛔ Dec 5 09:20 · sudo refused for mallory",
        "🛠 Dec 5 09:10 · sudo: arthur ran as root: apt &lt;upgrade&gt;",
        "🔑 Dec 5 08:50 · SSH login: deploy (publickey) from 203.0.113.7",
    ]
    assert buttons == [[("24 h", "logins:24h"), ("7 days", "logins:7d")]]
    assert rig.world.asked == ["logins:24h"]


def test_logins_range_and_its_buttons_edit_in_place(rig: Rig) -> None:
    rig.say("/logins 7d")
    rig.tap("logins:24h", message_id=9)
    rig.tap("logins:7d", message_id=9)
    assert rig.tg.texts() == ["No SSH logins or sudo in the last 7 days. All quiet~"]
    assert [e[1] for e in rig.tg.edits] == [
        "No SSH logins or sudo in the last 24 h. All quiet~",
        "No SSH logins or sudo in the last 7 days. All quiet~",
    ]
    assert rig.world.asked == ["logins:7d", "logins:24h", "logins:7d"]
    assert [replies.logins_range(a) for a in ("", "7", "week", "30d")] == ["24h", "7d", "7d", "24h"]


def test_logins_beyond_the_cap_point_to_the_dashboard(rig: Rig) -> None:
    rig.world.login_items = [
        {"alerts": [login_alert("SSHLogin", f"login {i}", f"2026-12-05T01:{i:02d}:00Z", f"e{i}")]}
        for i in range(35)
    ]
    rig.say("/logins")
    lines = rig.tg.texts()[0].splitlines()
    assert lines[0] == "<b>Logins and sudo, last 24 h</b> · 35"
    assert len(lines) == 1 + replies.LOGINS_MAX + 1
    assert lines[1].endswith("login 34") and lines[-1] == "… 5 more on the dashboard"


# ---- /silence, /silences, /unsilence ----


def silence_row(sid: str, alert: str, until: float, **more: Any) -> dict[str, Any]:
    """A silence as Alertmanager lists it: comment, by, state_ and matchers optional."""
    matcher = {"name": "alertname", "value": alert, "isRegex": False, "isEqual": True}
    return {
        "id": sid,
        "status": {"state": more.get("state_", "active")},
        "matchers": more.get("matchers") or [matcher],
        "endsAt": datetime.fromtimestamp(until, UTC).isoformat().replace("+00:00", ".123456789Z"),
        "comment": more.get("comment", ""),
        "createdBy": more.get("by", ""),
    }


def test_silence_asks_first_then_silences_one_alert(rig: Rig) -> None:
    rig.say("/silence sudocommand 1h30m apt <upgrade>")
    text, buttons = rig.tg.sent[0]
    assert text == (
        "Silence <b>SudoCommand</b> for 1 h 30 min (apt &lt;upgrade&gt;)? It isn't firing now."
    )
    assert buttons == [[("Silence", "silence:yes"), ("Cancel", "silence:no")]]
    assert rig.world.am == []
    rig.tap("silence:yes", message_id=1, age=30)
    assert rig.tg.edits == [
        (1, "Silenced SudoCommand until Dec 5 11:30. /silences to end it early~", [])
    ]
    made = rig.world.am[0]
    assert made["matchers"] == [
        {"name": "alertname", "value": "SudoCommand", "isRegex": False, "isEqual": True}
    ]
    assert made["comment"] == "apt <upgrade>"
    # The button works once.
    rig.tap("silence:yes", message_id=1)
    assert rig.tg.edits[1][1] == silences.SILENCE_EXPIRED and len(rig.world.am) == 1


def test_silence_says_when_the_alert_fires_now(rig: Rig) -> None:
    rig.world.state = state(firing=[alert("AppDown", app="shop")])
    rig.say("/silence AppDown 30m")
    rig.world.broken = "state"
    rig.say("/silence AppDown 30m")
    assert rig.tg.texts() == [
        "Silence <b>AppDown</b> for 30 min? It's firing now.",
        "Silence <b>AppDown</b> for 30 min?",
    ]


@pytest.mark.parametrize(
    ("typed", "said"),
    [
        ("", silences.USAGE),
        ("SudoCommand", silences.USAGE),
        ("FernHeartbeat 1h", "I won't silence FernHeartbeat"),
        ("fernheartbeat 1h", "I won't silence FernHeartbeat"),
        ("SudoComand 1h", "I don't know an alert called SudoComand. I know:\nAppDown, SSHLogin, SudoCommand"),
        ("SudoCommand soon", "I can't read soon as a time"),
        ("SudoCommand 25h", "A silence from here lasts 5 minutes to 24 hours."),
        ("SudoCommand 1m", "A silence from here lasts 5 minutes to 24 hours."),
    ],
)  # fmt: skip
def test_silence_refuses_what_the_rules_do_not_allow(rig: Rig, typed: str, said: str) -> None:
    rig.say(f"/silence {typed}".strip())
    text, buttons = rig.tg.sent[0]
    assert text.startswith(said) and buttons == []
    assert rig.bot_pending() == {}


def test_silence_cancel_an_old_button_and_one_from_before_a_restart(rig: Rig) -> None:
    rig.say("/silence SSHLogin 2h")
    rig.tap("silence:no", message_id=1)
    rig.say("/silence SSHLogin 2h")
    rig.tap("silence:yes", message_id=2, age=MAX_AGE_S + 1)
    rig.tap("silence:yes", message_id=77)
    assert [e[1] for e in rig.tg.edits] == [
        silences.SILENCE_CANCELLED,
        silences.SILENCE_EXPIRED,
        silences.SILENCE_EXPIRED,
    ]
    assert rig.world.am == []


def test_silence_when_vmalert_or_alertmanager_is_down(rig: Rig) -> None:
    rig.world.broken = "vmalert"
    rig.say("/silence SSHLogin 2h")
    rig.world.broken = ""
    rig.say("/silence SSHLogin 2h")
    rig.world.broken = "am"
    rig.tap("silence:yes", message_id=2)
    assert rig.tg.texts()[0].startswith("I can't tell right now: vmalert didn't answer")
    assert rig.tg.edits[0][1].startswith("I can't tell right now: Alertmanager didn't answer")


def test_silences_lists_the_live_ones_ending_soonest_first(rig: Rig) -> None:
    rig.world.am = [
        silence_row("bbbb-2", "SudoCommand", NOW + 7200, comment="upgrades", by="Fern (Telegram)"),
        silence_row("aaaa-1", "", NOW + 600, by="arthur", matchers=[
            {"name": "app", "value": "pitstop-.*", "isRegex": True, "isEqual": True},
            {"name": "severity", "value": "page", "isRegex": False, "isEqual": False},
        ]),
        silence_row("cccc-3", "AppDown", NOW - 60, state_="expired"),
    ]  # fmt: skip
    rig.say("/silences")
    text, buttons = rig.tg.sent[0]
    assert text.splitlines() == [
        "<b>Silenced now</b> · 2",
        "1. <b>app=~pitstop-.*, severity!=page</b> · until Dec 5 10:10 · by arthur",
        "2. <b>SudoCommand</b> · until Dec 5 12:00 · upgrades · by Fern (Telegram)",
    ]
    assert buttons == [[("Unsilence 1", "unsilence:aaaa-1"), ("Unsilence 2", "unsilence:bbbb-2")]]


def test_silences_when_nothing_is_silenced_or_alertmanager_is_down(rig: Rig) -> None:
    rig.say("/silences")
    rig.world.broken = "am"
    rig.say("/silences")
    assert rig.tg.texts()[0] == "Nothing is silenced. Every alert comes through~"
    assert rig.tg.texts()[1].startswith("I can't tell right now: Alertmanager didn't answer")


def test_unsilence_by_number_or_id(rig: Rig) -> None:
    rig.world.am = [
        silence_row("aaaa-1", "AppDown", NOW + 600),
        silence_row("bbbb-2", "SudoCommand", NOW + 7200),
    ]
    rig.say("/unsilence 2")
    rig.say("/unsilence aaaa")
    rig.say("/unsilence 5")
    rig.say("/unsilence aa")
    rig.say("/unsilence")
    assert rig.tg.texts() == [
        "Unsilenced SudoCommand. Its alerts come through again.",
        "Unsilenced AppDown. Its alerts come through again.",
        "There's no silence 5 now. /silences lists them.",
        "There's no silence aa now. /silences lists them.",
        "Say which: /unsilence 1, as /silences numbers them.",
    ]
    assert [x["status"]["state"] for x in rig.world.am] == ["expired", "expired"]


def test_an_unsilence_button_ends_it_and_refreshes_the_list_in_place(rig: Rig) -> None:
    rig.world.am = [
        silence_row("aaaa-1", "AppDown", NOW + 600),
        silence_row("bbbb-2", "SudoCommand", NOW + 7200),
    ]
    rig.tap("unsilence:aaaa-1", message_id=5)
    rig.tap("unsilence:aaaa-1", message_id=5)
    (_, first, buttons), (_, second, _) = rig.tg.edits
    assert first.splitlines()[0] == "Unsilenced AppDown. Its alerts come through again."
    assert "1. <b>SudoCommand</b>" in first
    assert buttons == [[("Unsilence 1", "unsilence:bbbb-2")]]
    assert second.startswith("There's no silence from that button now.")


def test_durations_are_read_and_said_plainly() -> None:
    read = silences.parse_duration
    assert [read(t) for t in ("30m", "1h", "2h30m", "1d", "90M")] == [1800, 3600, 9000, 86400, 5400]
    assert [read(t) for t in ("", "h", "1.5h", "-1h", "1 h", "1m1h")] == [None] * 6
    assert [silences.spoken(t) for t in (300, 5400, 86400)] == ["5 min", "1 h 30 min", "24 h"]


class FakeAlertmanager(BaseHTTPRequestHandler):
    """Records each call; answers as Alertmanager and vmalert do."""

    calls: ClassVar[list[tuple[str, str, Any]]] = []

    def _answer(self, body: Any) -> None:
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        self.calls.append(("GET", self.path, None))
        if self.path == "/api/v1/rules":
            rules = [
                {"name": "AppDown", "type": "alerting"},
                {"name": "app:availability", "type": "recording"},
            ]
            self._answer({"data": {"groups": [{"rules": rules}]}})
        else:
            self._answer([silence_row("x", "AppDown", NOW)])

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append(("POST", self.path, body))
        self._answer({"silenceID": "new"})

    def do_DELETE(self) -> None:
        self.calls.append(("DELETE", self.path, None))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        pass


def test_the_alertmanager_client_speaks_its_api() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAlertmanager)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        am = silences.Alertmanager(url)
        assert [x["id"] for x in am.silences()] == ["x"]
        until = am.silence(Request("SudoCommand", 3600, ""), NOW)
        am.expire("ab/c")
        assert silences.rule_names(url) == {"AppDown"} | silences.SECURITY_ALERTS
    finally:
        server.shutdown()
    assert until == NOW + 3600
    post = FakeAlertmanager.calls[1]
    assert post[:2] == ("POST", "/api/v2/silences")
    assert post[2]["createdBy"] == "Fern (Telegram)" and post[2]["comment"] == "from Telegram"
    assert post[2]["startsAt"] == "2026-12-05T03:00:00+00:00"
    assert post[2]["endsAt"] == "2026-12-05T04:00:00+00:00"
    assert FakeAlertmanager.calls[2][:2] == ("DELETE", "/api/v2/silence/ab%2Fc")
    with pytest.raises(SourceDown, match="Alertmanager didn't answer"):
        silences.Alertmanager("http://127.0.0.1:1").silences()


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
        def send(
            self,
            html: str,
            *,
            silent: bool = True,
            buttons: Buttons | None = None,
            shown: str | None = None,
        ) -> int:
            raise TelegramError("sendMessage was refused")

    tg = Refusing(Path())
    tg.inbox = [
        {"update_id": 1, "message": {"from": {"id": CHAT}, "chat": {"id": CHAT},
                                     "date": int(NOW), "text": "/help"}},
    ]  # fmt: skip
    b = Bot(
        tg,
        rig.rotator,
        rig.world.sources(),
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
        rig.world.sources(),
        BotConfig(tz=WIB, owner_id="", login_every_s=0, clock=lambda: NOW, sleep=sleep),
    )
    with pytest.raises(Stop):
        b.run_forever()
    assert waits == [5, 10, 20, 40, 60, 60]


# ---- Inside the gate: nothing Fern does may stop it ----


def test_a_message_that_breaks_something_is_skipped_and_the_loop_goes_on(rig: Rig) -> None:
    rig.tg.inbox = [
        {"update_id": 5, "message": {"from": {"id": CHAT}, "chat": {"id": CHAT},
                                     "date": int(NOW), "text": "/status"}},
        {"update_id": 6, "message": {"from": {"id": CHAT}, "chat": {"id": CHAT},
                                     "date": int(NOW), "text": "/help"}},
    ]  # fmt: skip
    rig.world.state = state(server={"cpus": "not a number"})  # int() fails in /status
    assert rig.bot.poll_once(0)
    assert rig.tg.texts() == [replies.help_text()]
    assert rig.bot.poll_once(0) and rig.tg.offsets == [0, 7]


def test_an_unreadable_secrets_file_is_a_failed_poll_not_a_crash(rig: Rig) -> None:
    class NoSecrets(FakeTelegram):
        def updates(self, offset: int, wait_s: int) -> list[dict[str, Any]]:
            raise FileNotFoundError("/secrets/telegram_bot_token")

    b = Bot(NoSecrets(Path()), rig.rotator, rig.world.sources(), BotConfig(WIB, "", 0))
    assert not b.poll_once(0)


def test_the_supervisor_starts_the_listener_again_after_it_fails(rig: Rig) -> None:
    runs: list[int] = []
    waits: list[float] = []

    class Stop(BaseException):
        pass

    class Failing(Bot):
        def run_forever(self) -> None:
            runs.append(1)
            raise RuntimeError("a bug")

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 3:
            raise Stop

    failing = Failing(rig.tg, rig.rotator, rig.world.sources(), BotConfig(WIB, "", 0))
    with pytest.raises(Stop):
        bot.supervise(failing, sleep)
    assert len(runs) == 3 and waits == [bot.RESTART_S] * 3


def test_odd_values_are_escaped_too() -> None:
    assert replies.when("<b>soon</b>", WIB) == "&lt;b&gt;soon&lt;/b&gt;"


# ---- In the gate ----


def test_fern_speaks_through_the_shared_bot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "telegram_bot_token").write_text("111:shared\n")
    (tmp_path / "telegram_chat_id").write_text(f"{CHAT}\n")
    urls: list[str] = []

    def urlopen(req: urllib.request.Request, timeout: float) -> io.BytesIO:
        urls.append(req.full_url)
        return io.BytesIO(b'{"ok": true, "result": {"message_id": 1}}')

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    Telegram("https://api.telegram.invalid", tmp_path).send("hi")
    assert urls == ["https://api.telegram.invalid/bot111:shared/sendMessage"]


def test_the_listener_runs_in_the_gate_unless_told_not_to(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FERN_LISTEN", raising=False)
    assert config.load_bot().listen
    monkeypatch.setenv("FERN_LISTEN", "false")
    assert not config.load_bot().listen


# ---- The dashboard's copy of the chat (ADR-017) ----


def test_what_arthur_types_goes_to_the_copy_with_its_time(rig: Rig) -> None:
    rig.say("/status", age=3)
    assert rig.notes.of("arthur") == [{"type": "arthur", "text": "/status", "at": NOW - 3}]


def test_a_tap_goes_to_the_copy_as_the_button_s_label(rig: Rig) -> None:
    rig.bot.handle(
        {
            "callback_query": {
                "id": "t1",
                "from": {"id": CHAT},
                "data": "check:*",
                "message": {
                    "message_id": 7,
                    "chat": {"id": CHAT},
                    "date": int(NOW - 1),
                    "reply_markup": keyboard([[("All", "check:*"), ("shop", "check:shop")]]),
                },
            }
        }
    )
    assert [e["text"] for e in rig.notes.of("tap")] == ["All"]
    # A message without its buttons: the tag stands in.
    rig.tap("check:shop")
    assert rig.notes.of("tap")[-1]["text"] == "check:shop"


def test_a_stranger_gets_no_answer_but_a_warning_in_the_copy(rig: Rig) -> None:
    rig.bot.handle(
        {
            "message": {
                "message_id": 1,
                "from": {"id": 111, "username": "mallory"},
                "chat": {"id": 111},
                "date": int(NOW),
                "text": "/login " + "x" * 500,
            }
        }
    )
    rig.tap("login:yes", sender=111)
    assert rig.tg.sent == [] and rig.notes.of("arthur") == []
    message, tap = rig.notes.of("note")
    assert message["level"] == tap["level"] == "warning"
    assert message["text"].startswith(
        "Ignored a message from mallory (user 111, chat 111): /login x"
    )
    assert len(message["text"]) <= 300
    assert tap["text"] == f"Ignored a button tap from ? (user 111, chat {CHAT})"


def test_an_old_message_is_in_the_copy_with_why_it_was_skipped(rig: Rig) -> None:
    rig.say("/login", age=MAX_AGE_S + 30)
    assert rig.tg.sent == []
    assert rig.notes.of("arthur")[0]["text"] == "/login"
    assert rig.notes.of("note")[0]["text"] == "Skipped that: it arrived 150 s late"


def test_a_failing_poll_is_noted_once_and_its_end_too(rig: Rig) -> None:
    rig.tg.failing = True
    assert not rig.bot.poll_once(0) and not rig.bot.poll_once(0)
    rig.tg.failing = False
    assert rig.bot.poll_once(0) and rig.bot.poll_once(0)
    assert [(e["level"], e["text"]) for e in rig.notes.of("note")] == [
        ("warning", "Fern can't read new messages: getUpdates was refused"),
        ("info", "Fern reads messages again"),
    ]


def test_a_broken_answer_is_noted(rig: Rig) -> None:
    def broken() -> dict[str, Any]:
        raise KeyError("x")

    rig.bot._src = replace(rig.world.sources(), state=broken)  # pyright: ignore[reportPrivateUsage]
    rig.tg.inbox = [
        {
            "update_id": 1,
            "message": {
                "message_id": 2,
                "from": {"id": CHAT},
                "chat": {"id": CHAT},
                "date": int(NOW),
                "text": "/status",
            },
        }
    ]
    assert rig.bot.poll_once(0)
    assert rig.notes.of("note")[-1]["text"] == "Fern couldn't answer: KeyError (in the gate's log)"


def answering(body: bytes) -> Any:
    def urlopen(req: urllib.request.Request, timeout: float) -> io.BytesIO:
        return io.BytesIO(body)

    return urlopen


def test_telegram_copies_what_it_sends_edits_and_deletes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "telegram_bot_token").write_text("111:shared\n")
    (tmp_path / "telegram_chat_id").write_text(f"{CHAT}\n")
    monkeypatch.setattr(
        urllib.request, "urlopen", answering(b'{"ok": true, "result": {"message_id": 5}}')
    )
    notes = Notes()
    tg = Telegram("https://api.telegram.invalid", tmp_path, notes)
    tg.send("<b>hi</b>", buttons=[[("Again", "check:shop")]])
    tg.send("secret", shown="hidden")
    tg.edit(5, "<b>again</b>")
    tg.delete(5)
    assert [(e["type"], e.get("html"), e.get("buttons")) for e in notes.events] == [
        ("fern", "<b>hi</b>", [["Again"]]),
        ("fern", "hidden", []),
        ("edit", "<b>again</b>", []),
        ("delete", None, None),
    ]
    assert all(e.get("message_id") == 5 for e in notes.events)


def test_a_refused_send_is_not_copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "telegram_bot_token").write_text("111:shared\n")
    (tmp_path / "telegram_chat_id").write_text(f"{CHAT}\n")
    monkeypatch.setattr(urllib.request, "urlopen", answering(b'{"ok": false}'))
    notes = Notes()
    with pytest.raises(TelegramError):
        Telegram("https://api.telegram.invalid", tmp_path, notes).send("hi")
    assert notes.events == []


def test_the_copy_waits_for_the_dashboard_and_counts_what_it_lost() -> None:
    posts: list[list[dict[str, Any]]] = []
    up = threading.Event()
    sleeps: list[float] = []

    def post(url: str, events: list[dict[str, Any]]) -> None:
        if not up.is_set():
            raise OSError("connection refused")
        posts.append(events)

    def sleep(s: float) -> None:
        sleeps.append(s)
        if len(sleeps) == 3:
            # The queue filled while the dashboard was away.
            for _ in range(transcript.QUEUE_MAX + 5):
                copy.record(transcript.note("flood"))
            up.set()

    copy = transcript.DashboardTranscript("http://dashboard.invalid/chat", post=post, sleep=sleep)
    copy.record(transcript.note("first"))
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and sum(len(p) for p in posts) < transcript.QUEUE_MAX:
        time.sleep(0.05)
    copy.flush()
    assert sleeps[:3] == [5.0, 10.0, 20.0]
    sent = [e["text"] for p in posts for e in p]
    assert sent[0] == "first"
    lost = [t for t in sent if t.endswith("chat events were lost")]
    assert lost and int(lost[0].split()[0]) >= 5


@pytest.mark.parametrize(("code", "posts"), [(400, 1), (404, 2), (500, 2)])
def test_a_refused_post_is_dropped_but_a_missing_dashboard_is_retried(
    code: int, posts: int
) -> None:
    import urllib.error

    tries: list[int] = []

    def post(url: str, events: list[dict[str, Any]]) -> None:
        tries.append(len(events))
        if len(tries) == 1:
            raise urllib.error.HTTPError(url, code, "no", Message(), None)

    copy = transcript.DashboardTranscript(
        "http://dashboard.invalid/chat", post=post, sleep=lambda s: None
    )
    copy.record(transcript.note("x"))
    copy.flush()
    copy.record(transcript.note("y"))
    copy.flush()
    # A refused batch is gone; a retried one is posted again, then the next.
    assert len(tries) == posts + 1


def test_no_copy_never_fails() -> None:
    transcript.NoTranscript().record(transcript.note("x"))
