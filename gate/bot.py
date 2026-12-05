"""Fern answers Arthur's commands in the alerts' chat, in a thread of the
gate (plan.md, ADR-016).

She asks Telegram for new messages and button taps (long polling), so no
port opens and nothing new is reachable from outside. She acts only on
Arthur's messages in the configured chat, skips anything older than two
minutes, and only reads, except /login and /silence, which ask first, and
/unsilence, which only brings alerts back.

Detection only: no command restarts anything, runs a shell, or touches a
firewall, SSH or an account.

What Arthur types and taps, and her own events, go to the dashboard's copy
of the chat (gate/transcript.py, ADR-017); what she sends goes there from
gate/telegram.py."""

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import tzinfo
from pathlib import Path
from typing import Any, Protocol, cast

from gate import lookup, replies, silences, transcript
from gate.config import BotSettings
from gate.lookup import Probe, SourceDown
from gate.silences import Request
from gate.telegram import Buttons, Telegram, TelegramError
from gate.transcript import NoTranscript, Transcript

log = logging.getLogger("fern")

# A reply: its text, and the buttons under it.
Answer = tuple[str, Buttons]

# A message older than this when it arrives is skipped, and a New login
# button older than this no longer works.
MAX_AGE_S = 120
# How long one getUpdates waits for something to arrive.
WAIT_S = 50
# After a failed poll: wait, doubling up to the cap.
BACKOFF_S = 5
BACKOFF_MAX_S = 60
# Apps probed at once by "All".
PROBES_AT_ONCE = 4
# After the listener itself fails, inside the gate: wait, then start again.
RESTART_S = 60
# Status's buttons: each answered as its command, in a new message.
COMMAND_TAPS = ("alerts", "apps", "server", "check")
# What the dashboard's copy keeps of a stranger's message.
STRANGER_TEXT_MAX = 200


class Rotator(Protocol):
    """The gate's Auth: the part /login needs."""

    def tick(self, now: float | None = None, *, force: bool = False) -> bool: ...
    def last_rotated(self) -> float | None: ...


@dataclass(frozen=True)
class Sources:
    """Where answers come from; the tests pass their own."""

    state: Callable[[], dict[str, Any]]
    probe: Callable[[str, str], Probe]
    # The messages Fern sent, newest first; before a message's id when given.
    feed: Callable[[int], list[dict[str, Any]]]
    # The last 24 h of traffic for every site, or one site's detail.
    traffic: Callable[[str], dict[str, Any]]
    # The SSH login and sudo messages in a range ("24h" or "7d").
    logins: Callable[[str], list[dict[str, Any]]]
    # Alertmanager's silences; silencing one alert until a time; ending one.
    silences: Callable[[], list[dict[str, Any]]]
    silence: Callable[[Request, float], float]
    unsilence: Callable[[str], None]
    # Every alert name the rules can raise.
    alert_names: Callable[[], set[str]]


def live_sources(b: BotSettings) -> Sources:
    am = silences.Alertmanager(b.alertmanager_url)
    return Sources(
        state=lambda: lookup.state(b.state_url),
        probe=lambda app, target: lookup.probe(b.blackbox_url, app, target),
        feed=lambda before: lookup.feed(b.feed_url, before),
        traffic=lambda site: lookup.traffic(b.traffic_url, site),
        logins=lambda range_name: lookup.logins(b.logins_url, range_name),
        silences=am.silences,
        silence=am.silence,
        unsilence=am.expire,
        alert_names=lambda: silences.rule_names(b.vmalert_url),
    )


@dataclass(frozen=True)
class BotConfig:
    tz: tzinfo
    owner_id: str
    login_every_s: float
    # Touched after each poll, for the healthcheck (`python -m gate alive`).
    alive_file: Path | None = None
    # The tests pass their own.
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep
    # The dashboard's copy of the chat (ADR-017).
    notes: Transcript = field(default_factory=NoTranscript)


def _obj(value: Any) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def parse_command(text: str) -> tuple[str, str] | None:
    """The command and what follows it: "/check@FernBot Shop" gives
    ("check", "Shop"). None for plain text."""
    if not text.startswith("/"):
        return None
    head, _, rest = text.strip().partition(" ")
    return head[1:].split("@", 1)[0].lower(), rest.strip()


def tapped_label(tag: str, message: dict[str, Any]) -> str:
    """The label of the button whose tag came back, as the message shows it."""
    rows = _obj(message.get("reply_markup")).get("inline_keyboard")
    for row in cast(list[Any], rows) if isinstance(rows, list) else []:
        for button in cast(list[Any], row) if isinstance(row, list) else []:
            if _obj(button).get("callback_data") == tag:
                return str(_obj(button).get("text", tag))
    return tag


def stranger(sender: dict[str, Any], message: dict[str, Any], what: str) -> str:
    """Who wrote to the bot, besides Arthur, for the copy of the chat."""
    name = sender.get("username") or sender.get("first_name") or "?"
    chat = _obj(message.get("chat")).get("id", "?")
    text = str(message.get("text", ""))[:STRANGER_TEXT_MAX]
    said = f": {text}" if text and what == "message" else ""
    return f"Ignored a {what} from {name} (user {sender.get('id', '?')}, chat {chat}){said}"


class Bot:
    def __init__(
        self,
        telegram: Telegram,
        rotator: Rotator,
        sources: Sources,
        config: BotConfig,
    ) -> None:
        self._tg = telegram
        self._rotator = rotator
        self._src = sources
        self._cfg = config
        self._clock = config.clock
        self._sleep = config.sleep
        self._offset = 0
        # Telegram stopped answering polls: noted once, and again when it's back.
        self._deaf = False
        # Each /silence waiting for its button, by the asking message's id.
        self._pending: dict[int, tuple[float, Request]] = {}

    # ---- The loop ----

    def start(self) -> None:
        """Puts the commands in this chat's `/` menu. Not fatal: typing works without."""
        if self._cfg.alive_file:
            self._cfg.alive_file.touch()
        self.note("Fern is listening for commands")
        try:
            self._tg.set_commands(replies.COMMANDS)
        except TelegramError as e:
            log.warning("could not set the command menu: %s", e)

    def run_forever(self) -> None:
        self.start()
        log.info("listening for commands")
        backoff = BACKOFF_S
        while True:
            if self.poll_once(WAIT_S):
                backoff = BACKOFF_S
                continue
            self._sleep(backoff)
            backoff = min(backoff * 2, BACKOFF_MAX_S)

    def poll_once(self, wait_s: int) -> bool:
        """Reads and answers what arrived. False when Telegram didn't answer."""
        try:
            updates = self._tg.updates(self._offset, wait_s)
        except (TelegramError, OSError) as e:
            # A refused getUpdates often means another poller on this bot;
            # OSError, an unreadable secrets file.
            log.warning("could not read new messages: %s", e)
            if not self._deaf:
                self.note(f"Fern can't read new messages: {e}", "warning")
                self._deaf = True
            return False
        if self._deaf:
            self.note("Fern reads messages again")
            self._deaf = False
        for update in updates:
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                # Moved on first, so a message that breaks something is
                # skipped, not read again forever.
                self._offset = max(self._offset, update_id + 1)
            try:
                self.handle(update)
            except TelegramError as e:
                log.warning("could not answer: %s", e)
                self.note(f"Fern couldn't answer: {e}", "warning")
            except Exception as e:
                # Never let one message stop the listener (it runs in the gate).
                log.exception("could not answer an update")
                self.note(
                    f"Fern couldn't answer: {type(e).__name__} (in the gate's log)", "warning"
                )
        if self._cfg.alive_file:
            self._cfg.alive_file.touch()
        return True

    def note(self, text: str, level: str = "info") -> None:
        self._cfg.notes.record(transcript.note(text, level))

    # ---- Who and when ----

    def _owner(self) -> str:
        return self._cfg.owner_id or self._tg.chat_id()

    def _from_arthur(self, sender: dict[str, Any], message: dict[str, Any]) -> bool:
        chat = str(_obj(message.get("chat")).get("id", ""))
        return chat == self._tg.chat_id() and str(sender.get("id", "")) == self._owner()

    def _age(self, message: dict[str, Any]) -> float:
        date = message.get("date")
        return self._clock() - date if isinstance(date, int | float) else float("inf")

    def handle(self, update: dict[str, Any]) -> None:
        if "message" in update:
            message = _obj(update["message"])
            sender = _obj(message.get("from"))
            # Anyone else gets no answer, not even an error.
            if not self._from_arthur(sender, message):
                self.note(stranger(sender, message, "message"), "warning")
                return
            date = message.get("date")
            at = float(date) if isinstance(date, int | float) else None
            self._cfg.notes.record(transcript.message("arthur", str(message.get("text", "")), at))
            if self._age(message) > MAX_AGE_S:
                log.info("skipped a message %.0f s old", self._age(message))
                self.note(f"Skipped that: it arrived {self._age(message):.0f} s late")
                return
            self.command(str(message.get("text", "")))
        elif "callback_query" in update:
            tap = _obj(update["callback_query"])
            message = _obj(tap.get("message"))
            if not self._from_arthur(_obj(tap.get("from")), message):
                self.note(stranger(_obj(tap.get("from")), message, "button tap"), "warning")
                return
            label = tapped_label(str(tap.get("data", "")), message)
            self._cfg.notes.record(transcript.message("tap", label))
            self.tap(str(tap.get("id", "")), str(tap.get("data", "")), message)

    # ---- Commands ----

    def _answers(self) -> dict[str, Callable[[str], Answer]]:
        """Each command, and how it's answered from what follows it."""
        tz = self._cfg.tz

        def from_state(reply: Callable[[dict[str, Any]], str]) -> Callable[[str], Answer]:
            return lambda _: (reply(self._src.state()), [])

        return {
            "status": lambda _: replies.status(self._src.state()),
            "ping": from_state(replies.ping),
            "alerts": from_state(lambda s: replies.alerts(s, tz)),
            "feed": lambda arg: self._feed(replies.feed_count(arg), 0),
            "apps": from_state(replies.apps),
            "check": self._check,
            "server": from_state(replies.server),
            "containers": from_state(replies.containers),
            "traffic": self._traffic,
            "logins": lambda arg: self._logins(replies.logins_range(arg)),
            "login": lambda _: self._login_ask(),
            "silences": lambda _: silences.listing(self._src.silences(), tz),
            "unsilence": lambda arg: (self._unsilence(arg), []),
        }

    def command(self, text: str) -> None:
        name, arg = parse_command(text) or ("help", "")
        if name == "silence":
            # Asks first, and remembers the request by its question's id.
            return self._silence_ask(arg)
        answer = self._answers().get(name)
        if answer is None:
            # /help, /start, and anything Fern doesn't understand.
            self._tg.send(replies.help_text())
            return
        self._reply(lambda: answer(arg))

    def _reply(self, answer: Callable[[], Answer]) -> None:
        try:
            text, buttons = answer()
        except SourceDown as e:
            text, buttons = replies.trouble(str(e)), []
        self._tg.send(replies.fit(text), buttons=buttons)

    def _traffic(self, arg: str) -> Answer:
        summary = self._src.traffic("")
        if summary.get("error"):
            return replies.trouble("the traffic counts didn't load"), []
        names = replies.site_names(summary)
        if not arg:
            return replies.traffic_summary(summary)
        if arg.lower() == "list":
            return replies.site_list(names), []
        matches = replies.match_site(arg, names)
        if len(matches) != 1:
            return replies.no_such_site(arg, names, matches), []
        detail = self._src.traffic(matches[0])
        if detail.get("error") or not detail.get("site"):
            return replies.trouble("the traffic counts didn't load"), []
        return replies.traffic_site(detail), []

    def _logins(self, range_name: str) -> Answer:
        return replies.logins(self._src.logins(range_name), range_name, self._cfg.tz)

    def _feed(self, n: int, before: int) -> Answer:
        return replies.feed(self._src.feed(before)[: n + 1], n, bool(before), self._cfg.tz)

    def _check(self, arg: str) -> tuple[str, Buttons]:
        targets = replies.app_targets(self._src.state())
        names = sorted(targets)
        if not arg:
            return replies.check_picker(names)
        if arg.lower() == "list":
            return replies.check_list(names), []
        match = next((n for n in names if n.lower() == arg.lower()), None)
        if match is None:
            return replies.unknown_app(arg, names), []
        return self._probe({match: targets[match]}, f"check:{match}")

    def _probe(self, targets: dict[str, str], again: str) -> tuple[str, Buttons]:
        with ThreadPoolExecutor(PROBES_AT_ONCE) as pool:
            probes = list(pool.map(self._src.probe, targets, targets.values()))
        return replies.check_result(probes, again)

    def _login_ask(self) -> tuple[str, Buttons]:
        too_soon = self._too_soon()
        return (too_soon, []) if too_soon else (replies.LOGIN_CONFIRM, replies.LOGIN_BUTTONS)

    def _too_soon(self) -> str:
        last = self._rotator.last_rotated()
        if last is None:
            return ""
        ago = self._clock() - last
        return replies.login_too_soon(int(ago // 60)) if ago < self._cfg.login_every_s else ""

    # ---- Silences ----

    def _silence_ask(self, arg: str) -> None:
        try:
            request = silences.read_request(arg, self._src.alert_names())
        except SourceDown as e:
            request = replies.trouble(str(e))
        if isinstance(request, str):
            self._tg.send(request)
            return
        try:
            firing: bool | None = request.alert in silences.firing_names(self._src.state())
        except SourceDown:
            firing = None
        message_id = self._tg.send(
            silences.confirm(request, firing), buttons=silences.SILENCE_BUTTONS
        )
        now = self._clock()
        self._pending = {k: v for k, v in self._pending.items() if now - v[0] < MAX_AGE_S}
        self._pending[message_id] = (now, request)

    def _silence_tap(self, yes: bool, message_id: int, message: dict[str, Any]) -> str:
        _, request = self._pending.pop(message_id, (0.0, None))
        if not yes:
            return silences.SILENCE_CANCELLED
        if request is None or self._age(message) > MAX_AGE_S:
            return silences.SILENCE_EXPIRED
        until = self._src.silence(request, self._clock())
        log.info("silenced %s for %d s", request.alert, request.seconds)
        return silences.silenced(request, until, self._cfg.tz)

    def _unsilence(self, key: str) -> str:
        if not key:
            return "Say which: /unsilence 1, as /silences numbers them."
        found = silences.find(self._src.silences(), key)
        if found is None:
            return silences.no_such(key)
        self._src.unsilence(str(found.get("id")))
        log.info("ended silence %s", found.get("id"))
        return silences.ended(found)

    def _unsilence_tap(self, silence_id: str) -> Answer:
        """Ends it, and shows what's still silenced in the same message."""
        everything = self._src.silences()
        found = next((s for s in silences.current(everything) if s.get("id") == silence_id), None)
        note = silences.no_such("from that button")
        if found is not None:
            self._src.unsilence(silence_id)
            log.info("ended silence %s", silence_id)
            note = silences.ended(found)
            everything = self._src.silences()
        text, buttons = silences.listing(everything, self._cfg.tz)
        return f"{note}\n\n{text}", buttons

    # ---- Button taps ----

    def tap(self, tap_id: str, tag: str, message: dict[str, Any]) -> None:
        # Stop the spinner first: an answer can take a few seconds.
        self._tg.answer_tap(tap_id)
        message_id = message.get("message_id")
        if not isinstance(message_id, int):
            return
        if tag in COMMAND_TAPS:
            self.command(f"/{tag}")
            return
        kind, _, rest = tag.partition(":")
        edit, text = self._edit, self._tg.edit
        handlers: dict[str, Callable[[], None]] = {
            # A site's detail adds to the summary, so it comes as a new message.
            "traffic": lambda: self.command(f"/traffic {rest}"),
            "logins": lambda: edit(message_id, lambda: self._logins(replies.logins_range(rest))),
            "feed": lambda: edit(message_id, lambda: self._feed_tap(tag)),
            "check": lambda: edit(message_id, lambda: self._check_tap(rest)),
            "login": lambda: text(message_id, self._login_tap(rest == "yes", message)),
            "silence": lambda: edit(
                message_id, lambda: (self._silence_tap(rest == "yes", message_id, message), [])
            ),
            "unsilence": lambda: edit(message_id, lambda: self._unsilence_tap(rest)),
        }
        handler = handlers.get(kind)
        if handler is None:
            log.info("ignored an unknown button")
            return
        handler()

    def _edit(self, message_id: int, answer: Callable[[], tuple[str, Buttons]]) -> None:
        """Answers in place, so Again doesn't fill the chat with repeats."""
        try:
            text, buttons = answer()
        except SourceDown as e:
            text, buttons = replies.trouble(str(e)), []
        self._tg.edit(message_id, replies.fit(text), buttons)

    def _feed_tap(self, tag: str) -> Answer:
        """A tap on "5 more": tag "feed:5:120" is the 5 messages before message 120."""
        _, n, before = (tag.split(":") + ["", ""])[:3]
        if not (n.isdigit() and before.isdigit()):
            return replies.feed([], 0, True, self._cfg.tz)
        return self._feed(replies.feed_count(n), int(before))

    def _check_tap(self, app: str) -> tuple[str, Buttons]:
        targets = replies.app_targets(self._src.state())
        if app == "*":
            if not targets:
                return replies.check_list([]), []
            return self._probe(dict(sorted(targets.items())), "check:*")
        if app not in targets:
            return replies.not_probed(app), []
        return self._probe({app: targets[app]}, f"check:{app}")

    def _login_tap(self, yes: bool, message: dict[str, Any]) -> str:
        if not yes:
            return replies.LOGIN_CANCELLED
        if self._age(message) > MAX_AGE_S:
            return replies.LOGIN_EXPIRED
        if too_soon := self._too_soon():
            return too_soon
        return replies.LOGIN_DONE if self._rotator.tick(force=True) else replies.LOGIN_FAILED


def supervise(bot: Bot, sleep: Callable[[float], None] = time.sleep) -> None:
    """Runs the listener inside the gate's process (`python -m gate serve`):
    whatever goes wrong in it, it starts again and the gate goes on."""
    while True:
        try:
            bot.run_forever()
        except Exception as e:
            log.exception("Fern's listener stopped; starting again in a minute")
            bot.note(
                f"Fern's listener stopped ({type(e).__name__}); starting again in a minute",
                "warning",
            )
        sleep(RESTART_S)


def alive(path: Path, now: float | None = None, max_age_s: float = 3 * WAIT_S) -> bool:
    """For the healthcheck: did the loop poll recently?"""
    now = time.time() if now is None else now
    try:
        return now - path.stat().st_mtime < max_age_s
    except OSError:
        return False
