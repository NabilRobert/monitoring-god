"""End to end: Fern answers Arthur's commands (gate/bot.py). The test writes
messages and button taps for the Telegram stand-in to serve; Fern, in the
gate, polls it, reads the dashboard's state over the internal port, asks
blackbox to probe the stand-in app, rotates the gate's login, and copies
the conversation to the dashboard's chat stream (ADR-017)."""

import json
import time
from typing import Any

import pytest

from e2e.stack import (
    CHAT_ID,
    DEMO_SITE,
    OUT,
    append,
    caddy_request,
    compose,
    line,
    messages,
    text_of,
    wait_for,
)

pytestmark = pytest.mark.e2e

STRANGER = 999


def inbox(update: dict[str, Any]) -> None:
    with (OUT / "messages" / "inbox.jsonl").open("a") as f:
        f.write(json.dumps(update) + "\n")


def say(text: str, *, sender: int = CHAT_ID, age: float = 0) -> None:
    inbox(
        {
            "message": {
                "message_id": int(time.time()),
                "from": {"id": sender},
                "chat": {"id": sender, "type": "private"},
                "date": int(time.time() - age),
                "text": text,
            }
        }
    )


def tap(tag: str, message_id: int) -> None:
    inbox(
        {
            "callback_query": {
                "id": f"tap-{tag}-{message_id}",
                "from": {"id": CHAT_ID},
                "data": tag,
                "message": {
                    "message_id": message_id,
                    "chat": {"id": CHAT_ID, "type": "private"},
                    "date": int(time.time()),
                },
            }
        }
    )


def calls(method: str) -> list[dict[str, Any]]:
    path = OUT / "messages" / "calls.jsonl"
    rows = [json.loads(r) for r in path.read_text().splitlines()] if path.exists() else []
    return [r for r in rows if r["method"] == method]


def wait_for_call(method: str, text: str, timeout: float = 60) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for row in calls(method):
            if text in str(row["body"].get("text", "")):
                return row
        time.sleep(1)
    raise AssertionError(f"no {method} containing {text!r}: {calls(method)[-3:]}")


def sent_id(text: str) -> int:
    """The message_id the stand-in gave Fern's message containing `text`."""
    return int(wait_for_call("sendMessage", text)["result"]["message_id"])


def test_fern_puts_her_commands_in_the_chat_menu(stack: object) -> None:
    deadline = time.time() + 60
    while not calls("setMyCommands") and time.time() < deadline:
        time.sleep(1)
    body = calls("setMyCommands")[0]["body"]
    assert body["scope"] == {"type": "chat", "chat_id": str(CHAT_ID)}
    assert [c["command"] for c in body["commands"]] == [
        "status", "ping", "alerts", "feed", "apps", "check", "server", "containers", "traffic",
        "logins", "login", "silence", "silences", "unsilence", "help"
    ]  # fmt: skip


def test_help_and_status_answer_with_the_dashboard_s_state(stack: object) -> None:
    say("/help")
    help_msg = wait_for_call("sendMessage", "Here's what I can do")["body"]
    assert str(help_msg["chat_id"]) == str(CHAT_ID)
    assert help_msg["disable_notification"] is True
    say("/status")
    status = wait_for_call("sendMessage", "Apps: ")["body"]
    assert "e2e-host" in status["text"]
    assert status["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "alerts"


def test_check_probes_the_app_now_and_again_edits_in_place(stack: object) -> None:
    # The dashboard knows the app once blackbox has been scraped.
    deadline = time.time() + 120
    while time.time() < deadline:
        say("/check list")
        time.sleep(5)
        if any("demo-app" in text_of(m) for m in messages() if "I can check" in text_of(m)):
            break
    say("/check demo-app")
    result = wait_for("✅ demo-app · up · 200")
    assert "Checked just now" in text_of(result)
    message_id = sent_id("✅ demo-app · up · 200")
    tap("check:demo-app", message_id)
    edit = wait_for_call("editMessageText", "demo-app · up")
    assert edit["body"]["message_id"] == message_id
    assert calls("answerCallbackQuery"), "the tap was never acknowledged"


def test_apps_server_containers_and_ping_answer_from_the_state(stack: object) -> None:
    say("/apps")
    assert "<b>demo-app</b>" in wait_for_call("sendMessage", "<b>Apps</b> · ")["body"]["text"]
    say("/server")
    server = wait_for_call("sendMessage", "<b>Server</b> · ")["body"]["text"]
    # The host metrics are Docker's VM's, real ones: Vector reads /proc.
    assert "e2e-host" in server and "Load " in server
    say("/ping")
    ping = wait_for_call("sendMessage", "<b>Monitoring</b> · ")["body"]["text"]
    assert "Alertmanager" in ping and "Host metrics:" in ping
    say("/containers")
    # "Nothing needs a look: ..." or "... need a look", whatever runs here.
    wait_for_call("sendMessage", "need")


def test_feed_shows_a_message_fern_just_sent(stack: object) -> None:
    append(line("Accepted publickey for feedtest from 203.0.113.8 port 51000 ssh2"))
    wait_for("SSH login: feedtest (publickey) from 203.0.113.8")
    # The same message reaches the dashboard's copy through Alertmanager's webhook.
    deadline = time.time() + 60
    texts: list[str] = []
    while time.time() < deadline:
        say("/feed 3")
        time.sleep(5)
        texts = [str(r["body"].get("text", "")) for r in calls("sendMessage")]
        if any("The last" in t and "user feedtest" in t for t in texts):
            return
    raise AssertionError(f"/feed never listed the login: {texts[-3:]}")


def until_reply(command: str, text: str, timeout: float = 150) -> str:
    """Sends the command every 10 s until a reply contains the text: for
    answers that wait on a scrape or the dashboard's cache."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        say(command)
        time.sleep(10)
        for row in calls("sendMessage"):
            if text in str(row["body"].get("text", "")):
                return str(row["body"]["text"])
    raise AssertionError(f"no reply to {command} containing {text!r}")


def test_traffic_counts_the_front_caddy_s_log(stack: object) -> None:
    browser = "Mozilla/5.0 (X11; Linux x86_64) Firefox/140.0"
    with (OUT / "caddy" / "logs" / "access.log").open("a") as f:
        for ip in ("203.0.113.21", "203.0.113.22"):
            f.write(caddy_request("/fern-page", browser, ip) + "\n")
    summary = until_reply("/traffic", f"{DEMO_SITE} · ")
    assert "Visitors, last 24 h" in summary and "Top countries: 🇮🇩 ID" in summary
    detail = until_reply("/traffic demo", f"<b>{DEMO_SITE}</b> · last 24 h")
    assert "Page views" in detail and "/fern-page" in detail


def test_logins_lists_an_ssh_login_fern_just_sent(stack: object) -> None:
    append(line("Accepted publickey for loginstest from 203.0.113.9 port 51001 ssh2"))
    wait_for("SSH login: loginstest (publickey) from 203.0.113.9")
    text = until_reply("/logins", "· SSH login: loginstest", timeout=60)
    assert text.startswith("<b>Logins and sudo, last 24 h</b>")


def am_silences() -> list[dict[str, Any]]:
    """Alertmanager's own list, asked from inside the stack."""
    raw = compose(
        "exec", "-T", "vector", "wget", "-q", "-O", "-", "http://alertmanager:9093/api/v2/silences"
    )
    rows: list[dict[str, Any]] = json.loads(raw)
    return rows


def test_silence_asks_first_then_alertmanager_holds_it_and_a_tap_ends_it(stack: object) -> None:
    say("/silence SudoCommand 1h e2e check")
    ask = sent_id("Silence <b>SudoCommand</b> for 1 h (e2e check)?")
    tap("silence:yes", ask)
    wait_for_call("editMessageText", "Silenced SudoCommand until")
    live = [x for x in am_silences() if x["status"]["state"] == "active"]
    assert [(x["matchers"][0]["value"], x["createdBy"], x["comment"]) for x in live] == [
        ("SudoCommand", "Fern (Telegram)", "e2e check")
    ]
    say("/silences")
    listing = wait_for_call("sendMessage", "<b>Silenced now</b> · 1")
    button = listing["body"]["reply_markup"]["inline_keyboard"][0][0]
    assert button["text"] == "Unsilence 1"
    tap(button["callback_data"], int(listing["result"]["message_id"]))
    wait_for_call("editMessageText", "Unsilenced SudoCommand.")
    assert not [x for x in am_silences() if x["status"]["state"] == "active"]


def test_fern_never_silences_her_heartbeat(stack: object) -> None:
    say("/silence FernHeartbeat 1h")
    wait_for_call("sendMessage", "I won't silence FernHeartbeat")


def test_a_stranger_and_an_old_message_get_no_answer(stack: object) -> None:
    before = len(messages())
    say("/status", sender=STRANGER)
    say("/alerts", age=600)
    # A message that does count, sent after: once it's answered, the two
    # before it have been read and skipped.
    say("/help")
    deadline = time.time() + 60
    while len(messages()) == before and time.time() < deadline:
        time.sleep(1)
    new = messages()[before:]
    assert [text_of(m).splitlines()[0] for m in new] == ["Here's what I can do ~"]


def test_login_asks_first_then_rotates_the_gate_s_login(stack: object) -> None:
    def logins_logged() -> int:
        # The gate writes logins to its log here (GATE_DELIVER: log), never
        # as a recorded Telegram message; it wrote one as it started.
        return compose("logs", "--no-color", "gate").count("gate login: username")

    before = logins_logged()
    say("/login")
    message_id = sent_id("signs everyone out, you too")
    tap("login:yes", message_id)
    done = wait_for_call("editMessageText", "Done. The new login is pinned")
    assert done["body"]["message_id"] == message_id
    assert logins_logged() == before + 1


def chat_copy() -> list[tuple[str, str]]:
    """The dashboard's copy of the chat, read from its database: (type, text)."""
    script = (
        "import json, sqlite3\n"
        "rows = sqlite3.connect('/data/dashboard.db').execute("
        "'SELECT type, body FROM chat ORDER BY id').fetchall()\n"
        "print(json.dumps(rows))"
    )
    out: list[tuple[str, str]] = []
    for kind, raw in json.loads(compose("exec", "-T", "dashboard", "python", "-c", script)):
        body = json.loads(raw)
        spans = [s["t"] for b in body.get("blocks", []) for s in b["spans"]]
        out.append((kind, body.get("text") or "".join(spans)))
    return out


def test_the_conversation_reaches_the_dashboard_s_chat_stream(stack: object) -> None:
    def counts() -> tuple[int, int]:
        copy = chat_copy()
        asked = copy.count(("arthur", "/ping"))
        answered = sum(1 for k, t in copy if k == "fern" and t.startswith("Monitoring · "))
        return asked, answered

    asked, answered = counts()
    say("/ping")
    say("/status", sender=STRANGER)
    deadline = time.time() + 60
    while counts() != (asked + 1, answered + 1) and time.time() < deadline:
        time.sleep(1)
    assert counts() == (asked + 1, answered + 1), chat_copy()[-6:]
    notes = [t for k, t in chat_copy() if k == "note"]
    assert "Fern is listening for commands" in notes
    assert any(t.startswith(f"Ignored a message from ? (user {STRANGER}") for t in notes)
