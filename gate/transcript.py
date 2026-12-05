"""The chat's copy for the dashboard (ADR-017): what Fern sends, edits and
deletes, what Arthur types and taps, and her own events (a stranger
writing, a failed poll, a failed sign-in at the gate).

Telegram can't give a bot its chat's history, so the copy starts when
this runs and holds only what passes through the gate. Alerts don't:
Alertmanager sends them itself, and the dashboard already keeps those.

Posted to the dashboard's unpublished port from a thread of its own, so
a slow or absent dashboard never holds up Fern or the gate: events wait
in a bounded queue while it's away, and the newest are dropped once the
queue is full (with a note saying how many)."""

import json
import logging
import queue
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

log = logging.getLogger("transcript")

QUEUE_MAX = 500
# Sent together: what arrives within this long of the first.
BATCH_MAX = 50
BATCH_WAIT_S = 0.3
# After a failed post: wait, doubling up to the cap, then post the same batch.
RETRY_S = 5.0
RETRY_MAX_S = 60.0
# The dashboard answers these to a post it will never take (dashboard/chat.py).
# A 404 is retried: a dashboard older than the gate, mid-deploy.
REFUSED = (400, 413)
# What the dashboard keeps of a stranger's message, or any note.
NOTE_MAX = 300

Event = dict[str, Any]


class Transcript(Protocol):
    def record(self, event: Event) -> None: ...


class NoTranscript:
    """Records nothing: GATE_CHAT_LOG_URL is empty, or a test."""

    def record(self, event: Event) -> None:
        pass


def message(who: str, text: str, at: float | None = None) -> Event:
    """Something Arthur typed (who="arthur"), or a button he tapped (who="tap")."""
    return {"type": who, "text": text[:4096], "at": time.time() if at is None else at}


def sent(message_id: int, html: str, buttons: list[list[str]]) -> Event:
    return {
        "type": "fern",
        "message_id": message_id,
        "html": html,
        "buttons": buttons,
        "at": time.time(),
    }


def edited(message_id: int, html: str, buttons: list[list[str]]) -> Event:
    return {**sent(message_id, html, buttons), "type": "edit"}


def deleted(message_id: int) -> Event:
    return {"type": "delete", "message_id": message_id, "at": time.time()}


def note(text: str, level: str = "info") -> Event:
    """One of Fern's or the gate's own events: "info" or "warning"."""
    return {"type": "note", "level": level, "text": text[:NOTE_MAX], "at": time.time()}


class DashboardTranscript:
    def __init__(
        self,
        url: str,
        *,
        post: Callable[[str, list[Event]], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._url = url
        self._post = post or _post
        self._sleep = sleep
        self._queue: queue.Queue[Event] = queue.Queue(QUEUE_MAX)
        self._dropped = 0
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def record(self, event: Event) -> None:
        """Never blocks, never raises."""
        self._start()
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            with self._lock:
                self._dropped += 1

    def flush(self, timeout: float = 5.0) -> None:
        """Waits until what was recorded is posted, at most `timeout`
        (`python -m gate rotate` exits right after)."""
        end = time.monotonic() + timeout
        while self._queue.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.05)

    def _start(self) -> None:
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="transcript", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        while True:
            batch = self._next_batch()
            self._send(batch)
            for _ in batch:
                self._queue.task_done()

    def _next_batch(self) -> list[Event]:
        batch = [self._queue.get()]
        end = time.monotonic() + BATCH_WAIT_S
        while len(batch) < BATCH_MAX:
            try:
                batch.append(self._queue.get(timeout=max(0.0, end - time.monotonic())))
            except queue.Empty:
                break
        return batch

    def _send(self, batch: list[Event]) -> None:
        """Posts until the dashboard takes it: the queue fills behind it meanwhile."""
        wait = RETRY_S
        failing = False
        while True:
            with self._lock:
                dropped, self._dropped = self._dropped, 0
            body = batch + (
                [note(f"{dropped} chat events were lost", "warning")] if dropped else []
            )
            try:
                self._post(self._url, body)
            except Exception as e:  # noqa: BLE001
                if isinstance(e, urllib.error.HTTPError) and e.code in REFUSED:
                    # Retrying can't help: drop it, so the queue keeps moving.
                    log.warning("the dashboard refused %d chat events (HTTP %d)", len(body), e.code)
                    return
                with self._lock:
                    self._dropped += dropped
                if not failing:
                    log.warning("could not reach the dashboard's chat log (%s)", type(e).__name__)
                    failing = True
                self._sleep(wait)
                wait = min(wait * 2, RETRY_MAX_S)
                continue
            if failing:
                log.info("the dashboard's chat log is back")
            return


def _post(url: str, events: list[Event]) -> None:
    req = urllib.request.Request(
        url,
        data=json.dumps({"events": events}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()
