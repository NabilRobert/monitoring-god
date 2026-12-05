"""The chat's copy (ADR-017): what the gate posts about Fern's messages,
checked, and Telegram's HTML turned into plain pieces the page lays out
itself, so no HTML from the chat ever reaches the page as HTML.

Telegram's HTML is a small set: b, i, u, s, code, pre, blockquote, a. A
message becomes blocks (plain, a quote, or preformatted), each a list of
spans: text with the styles around it. Any other tag is dropped and its
text kept; a link survives only to an https:// address."""

import math
import time
from html.parser import HTMLParser
from typing import Any, cast

TYPES = ("arthur", "tap", "fern", "edit", "delete", "note")
LEVELS = ("info", "warning")
EVENTS_MAX = 100
TEXT_MAX = 4096
HTML_MAX = 8192
BUTTON_ROWS_MAX = 10
BUTTONS_PER_ROW_MAX = 8
LABEL_MAX = 64
# An event's own time is kept if it's this close to now; else now.
CLOCK_SLACK_S = 86400

# Telegram's tags, and their other names, as span styles.
STYLES = {
    "b": "b", "strong": "b",
    "i": "i", "em": "i",
    "u": "u", "ins": "u",
    "s": "s", "strike": "s", "del": "s",
    "code": "code",
    "tg-spoiler": "spoiler",
}  # fmt: skip
BLOCKS = ("blockquote", "pre")


class BadEvent(ValueError):
    pass


Span = dict[str, Any]
Block = dict[str, Any]


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._styles: list[str] = []
        self._links: list[str | None] = []
        self._block = "text"
        self._spans: list[Span] = []

    def _close_block(self) -> None:
        if self._spans:
            self._spans[0]["t"] = self._spans[0]["t"].lstrip("\n")
            self._spans[-1]["t"] = self._spans[-1]["t"].rstrip("\n")
            spans = [s for s in self._spans if s["t"]]
            if spans:
                self.blocks.append({"kind": self._block, "spans": spans})
        self._spans = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in BLOCKS:
            self._close_block()
            self._block = "quote" if tag == "blockquote" else "pre"
        elif tag in STYLES:
            self._styles.append(STYLES[tag])
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self._links.append(href if href.startswith("https://") else None)

    def handle_endtag(self, tag: str) -> None:
        if tag in BLOCKS:
            self._close_block()
            self._block = "text"
        elif tag in STYLES and STYLES[tag] in self._styles:
            # The innermost of that style: Telegram's HTML is well nested.
            del self._styles[len(self._styles) - 1 - self._styles[::-1].index(STYLES[tag])]
        elif tag == "a" and self._links:
            self._links.pop()

    def handle_data(self, data: str) -> None:
        span: Span = {"t": data}
        for style in set(self._styles):
            span[style] = True
        link = self._links[-1] if self._links else None
        if link:
            span["href"] = link
        self._spans.append(span)

    def close(self) -> None:
        super().close()
        self._close_block()


def blocks(html: str) -> list[Block]:
    reader = _Reader()
    reader.feed(html[:HTML_MAX])
    reader.close()
    return reader.blocks


def _text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        raise BadEvent("a text that isn't one")
    return value[:limit]


def _buttons(value: Any) -> list[list[str]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise BadEvent("buttons that aren't a list")
    rows: list[list[str]] = []
    for row in cast(list[Any], value)[:BUTTON_ROWS_MAX]:
        if not isinstance(row, list):
            raise BadEvent("a button row that isn't a list")
        rows.append([_text(b, LABEL_MAX) for b in cast(list[Any], row)[:BUTTONS_PER_ROW_MAX]])
    return rows


def _at(value: Any, now: float) -> float:
    number = isinstance(value, int | float) and not isinstance(value, bool)
    if number and math.isfinite(value) and abs(now - value) <= CLOCK_SLACK_S:
        return float(value)
    return now


def _message_id(e: dict[str, Any]) -> int:
    mid = e.get("message_id")
    if not isinstance(mid, int) or isinstance(mid, bool):
        raise BadEvent("no message id")
    return mid


def parse(body: Any, now: float | None = None) -> list[dict[str, Any]]:
    """The gate's post, checked: each event's type, time and what it says.
    Raises BadEvent for anything else."""
    now = time.time() if now is None else now
    raw = cast(dict[str, Any], body).get("events") if isinstance(body, dict) else None
    if not isinstance(raw, list) or len(cast(list[Any], raw)) > EVENTS_MAX:
        raise BadEvent("not a list of at most 100 events")
    events: list[dict[str, Any]] = []
    for item in cast(list[Any], raw):
        if not isinstance(item, dict):
            raise BadEvent("an event that isn't an object")
        e = cast(dict[str, Any], item)
        kind = e.get("type")
        if kind not in TYPES:
            raise BadEvent("an unknown event type")
        out: dict[str, Any] = {"type": kind, "at": _at(e.get("at"), now)}
        if kind in ("fern", "edit"):
            out["message_id"] = _message_id(e)
            out["blocks"] = blocks(_text(e.get("html"), HTML_MAX))
            out["buttons"] = _buttons(e.get("buttons"))
        elif kind == "delete":
            out["message_id"] = _message_id(e)
        else:
            out["text"] = _text(e.get("text"), TEXT_MAX)
            if kind == "note":
                out["level"] = e.get("level") if e.get("level") in LEVELS else "info"
        events.append(out)
    return events
