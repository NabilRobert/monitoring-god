"""The chat's copy on the dashboard (ADR-017): what the gate posts, checked
(dashboard/chat.py), Telegram's HTML as plain pieces, the store's rows
with their edits and deletions, and the one stream the page reads."""

import http.client
import json
import time
from pathlib import Path
from typing import Any

import pytest

from dashboard import chat, feed
from dashboard.store import CHAT_ROWS_MAX, FEED_RETENTION_S, Store
from tests.test_dashboard import NOW, call, servers, webhook

__all__ = ["servers"]


def fern(message_id: int, html: str, at: float = NOW, buttons: Any = None) -> dict[str, Any]:
    return {"type": "fern", "message_id": message_id, "html": html, "buttons": buttons, "at": at}


# ---- Telegram's HTML ----


def test_html_becomes_blocks_of_styled_spans() -> None:
    html = (
        "🔑 <b>Today's login</b> · e2e &amp; co\n<i>Keep it, <b>okay</b>?</i>\n\n"
        "<blockquote>Username: <code>abc</code></blockquote>\n⏳ Until <u>07:00</u>"
    )
    assert chat.blocks(html) == [
        {
            "kind": "text",
            "spans": [
                {"t": "🔑 "},
                {"t": "Today's login", "b": True},
                {"t": " · e2e & co\n"},
                {"t": "Keep it, ", "i": True},
                {"t": "okay", "i": True, "b": True},
                {"t": "?", "i": True},
            ],
        },
        {"kind": "quote", "spans": [{"t": "Username: "}, {"t": "abc", "code": True}]},
        {"kind": "text", "spans": [{"t": "⏳ Until "}, {"t": "07:00", "u": True}]},
    ]


def test_only_https_links_survive_and_other_tags_keep_only_their_text() -> None:
    html = (
        '<a href="https://example.org/runbook">Runbook</a> '
        '<a href="javascript:alert(1)">x</a> <script>alert(1)</script>'
        '<img src=x onerror="alert(1)"><pre>docker compose ps</pre>'
    )
    blocks = chat.blocks(html)
    assert blocks[0]["spans"][0] == {"t": "Runbook", "href": "https://example.org/runbook"}
    assert {"t": "x"} in blocks[0]["spans"]
    # The script's text stays text: the page shows it, never runs it.
    assert {"t": "alert(1)"} in blocks[0]["spans"]
    assert blocks[-1] == {"kind": "pre", "spans": [{"t": "docker compose ps"}]}
    assert "onerror" not in json.dumps(blocks)


# ---- What the gate posts ----


def test_events_are_checked_and_shaped() -> None:
    events = chat.parse(
        {
            "events": [
                {"type": "arthur", "text": "/status", "at": NOW - 5},
                fern(7, "<b>OK</b>", buttons=[["Alerts", "Apps"]]),
                {"type": "edit", "message_id": 7, "html": "again", "at": NOW},
                {"type": "delete", "message_id": 7, "at": NOW},
                {"type": "note", "text": "hm", "level": "loud", "at": NOW + 10 * 86400},
            ]
        },
        now=NOW,
    )
    assert events[0] == {"type": "arthur", "at": NOW - 5, "text": "/status"}
    assert events[1]["blocks"] == [{"kind": "text", "spans": [{"t": "OK", "b": True}]}]
    assert events[1]["buttons"] == [["Alerts", "Apps"]]
    assert events[2]["buttons"] == [] and events[3] == {
        "type": "delete",
        "at": NOW,
        "message_id": 7,
    }
    # A time far from now is replaced by now; an unknown level is info.
    assert events[4] == {"type": "note", "at": NOW, "text": "hm", "level": "info"}


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"events": "x"},
        {"events": [{"type": "shell", "text": "rm"}]},
        {"events": [{"type": "fern", "html": "x"}]},
        {"events": [{"type": "edit", "message_id": True, "html": "x"}]},
        {"events": [{"type": "arthur", "text": 5}]},
        {"events": [fern(1, "x", buttons=["not a row"])]},
        {"events": [{"type": "note", "text": "x"}] * (chat.EVENTS_MAX + 1)},
    ],
)
def test_anything_else_is_refused(body: Any) -> None:
    with pytest.raises(chat.BadEvent):
        chat.parse(body, now=NOW)


def test_long_texts_and_many_buttons_are_cut() -> None:
    (e,) = chat.parse({"events": [fern(1, "x", buttons=[["y" * 100] * 20] * 20)]}, now=NOW)
    assert len(e["buttons"]) == chat.BUTTON_ROWS_MAX
    assert len(e["buttons"][0]) == chat.BUTTONS_PER_ROW_MAX
    assert len(e["buttons"][0][0]) == chat.LABEL_MAX


# ---- The store ----


def add(store: Store, *events: dict[str, Any], now: float = NOW) -> None:
    store.add_chat(chat.parse({"events": list(events)}, now=now), now=now)


def test_edits_and_deletions_change_fern_s_newest_message_with_that_id(tmp_path: Path) -> None:
    store = Store(tmp_path / "d.db")
    add(store, fern(7, "old one", at=NOW - 60), fern(7, "<b>first</b>", at=NOW - 30))
    add(store, {"type": "arthur", "text": "/check", "at": NOW - 20})
    _, cursor_alert = store.chat_cursors()
    seq, _ = store.chat_cursors()
    add(store, {"type": "edit", "message_id": 7, "html": "second", "buttons": [["Again"]]})
    # A message sent before the copy began: nothing to change.
    add(store, {"type": "delete", "message_id": 99})
    changed = store.chat_since(seq, cursor_alert, 100)
    assert len(changed) == 1
    assert changed[0]["edited"] and changed[0]["buttons"] == [["Again"]]
    assert changed[0]["blocks"] == [{"kind": "text", "spans": [{"t": "second"}]}]
    seq, _ = store.chat_cursors()
    add(store, {"type": "delete", "message_id": 7})
    (gone,) = store.chat_since(seq, cursor_alert, 100)
    assert gone["deleted"] and gone["key"] == changed[0]["key"]
    old = [i for i in store.chat_before(NOW + 1, 10) if i["type"] == "fern"]
    assert [i["deleted"] for i in old] == [True, False]


def test_the_copy_keeps_30_days_and_a_capped_number_of_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "d.db")
    add(
        store,
        {"type": "note", "text": "old", "at": NOW - FEED_RETENTION_S - 10},
        now=NOW - FEED_RETENTION_S,
    )
    add(store, {"type": "note", "text": "new", "at": NOW})
    assert [i["text"] for i in store.chat_before(NOW + 1, 10)] == ["new"]
    monkeypatch.setattr("dashboard.store.CHAT_ROWS_MAX", 3)
    for n in range(5):
        add(store, {"type": "note", "text": f"n{n}", "at": NOW + n})
    assert [i["text"] for i in store.chat_before(NOW + 10, 10)] == ["n4", "n3", "n2"]
    assert CHAT_ROWS_MAX == 10_000


def test_the_sequence_survives_a_restart(tmp_path: Path) -> None:
    add(Store(tmp_path / "d.db"), {"type": "note", "text": "a", "at": NOW})
    store = Store(tmp_path / "d.db")
    assert store.chat_cursors()[0] == 1
    add(store, {"type": "note", "text": "b", "at": NOW})
    assert [i["text"] for i in store.chat_since(1, 0, 10)] == ["b"]


# ---- Over HTTP ----


def get(port: int, path: str) -> dict[str, Any]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", path, headers={"Cookie": "gate=ok"})
    resp = conn.getresponse()
    assert resp.status == 200
    return json.loads(resp.read())


def post(port: int, *events: dict[str, Any]) -> int:
    return call(port, "POST", "/chat", json.dumps({"events": list(events)}).encode()).status


def test_the_gate_posts_on_the_hidden_port_and_the_page_reads_one_stream(
    servers: tuple[int, int, Any],
) -> None:
    ui, hook, app = servers
    now = time.time()
    assert post(hook, {"type": "arthur", "text": "/status", "at": now - 30}) == 200
    app.store.add_notification(feed.parse(webhook(app="shop"), now=now - 20), now=now)
    assert post(hook, fern(5, "<b>All fine</b>", at=now - 10)) == 200
    assert post(hook, {"type": "shell"}) == 400
    assert call(hook, "POST", "/chat", b"not json").status == 400

    page = get(ui, "/api/chat")
    assert [i["type"] for i in page["items"]] == ["fern", "alert", "arthur"]
    assert page["items"][1]["alert"]["commonLabels"]["app"] == "shop"
    assert page["older"] is None and page["seq"] == 2 and page["alert"] == 1

    assert post(hook, {"type": "edit", "message_id": 5, "html": "Now not", "at": now}) == 200
    changes = get(ui, f"/api/chat?seq={page['seq']}&alert={page['alert']}")
    assert [(i["key"], i["edited"]) for i in changes["items"]] == [(page["items"][0]["key"], True)]
    assert changes["seq"] == 3


def test_the_stream_pages_back_by_time(servers: tuple[int, int, Any]) -> None:
    ui, hook, _ = servers
    now = time.time()
    for n in range(70):
        post(hook, {"type": "note", "text": f"n{n}", "at": now - 100 + n})
    first = get(ui, "/api/chat")
    assert len(first["items"]) == 60 and first["items"][0]["text"] == "n69"
    rest = get(ui, f"/api/chat?before={first['older']}")
    assert [i["text"] for i in rest["items"]] == [f"n{n}" for n in range(9, -1, -1)]
    assert rest["older"] is None


def test_the_stream_needs_the_gate_and_the_post_stays_off_the_page_port(
    servers: tuple[int, int, Any],
) -> None:
    ui, hook, _ = servers
    assert call(ui, "GET", "/api/chat").status == 401
    assert call(ui, "POST", "/chat", b'{"events": []}', cookie="gate=ok").status == 501
    assert call(hook, "GET", "/api/chat").status == 404
