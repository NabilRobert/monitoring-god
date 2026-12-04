"""End to end: Fern's heartbeat (ADR-015). The outside check only knows
Fern is down when the beats stop, so both halves are tested: they arrive
every minute, and they stop when part of the chain does.

Runs after test_e2e_3_quiet.py (pytest orders files by name), because it
stops vmalert for a few minutes."""

import json
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

import pytest

from e2e.stack import OUT, compose, messages, text_of

pytestmark = pytest.mark.e2e

BEAT_EVERY_S = 60
# Alertmanager's group interval plus a late flush.
MAX_GAP_S = 90
# vmalert's last alert lives about four evaluations in Alertmanager, then
# the group has nothing firing and the beats stop.
STOP_WITHIN_S = 300
RESUME_WITHIN_S = 180


def beats() -> list[float]:
    path = OUT / "messages" / "heartbeats.jsonl"
    if not path.exists():
        return []
    return [float(json.loads(row)["received_at"]) for row in path.read_text().splitlines()]


def wait_until(condition: Callable[[], bool], timeout: float, what: str) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return
        time.sleep(5)
    raise AssertionError(f"{what} within {timeout:.0f} s; beats at {beats()[-6:]}")


def test_the_heartbeat_reaches_the_outside_check_every_minute(stack: Path):
    wait_until(lambda: len(beats()) >= 3, 4 * BEAT_EVERY_S, "three heartbeats")
    times = beats()[-6:]
    gaps = [b - a for a, b in pairwise(times)]
    assert max(gaps) < MAX_GAP_S, gaps
    assert time.time() - times[-1] < MAX_GAP_S


def test_the_heartbeat_is_never_a_telegram_message(stack: Path):
    assert beats(), "no heartbeat at all"
    assert not [m for m in messages() if "Heartbeat" in text_of(m)]


def test_the_heartbeat_stops_when_the_chain_breaks_and_comes_back(stack: Path):
    compose("stop", "vmalert")
    try:
        wait_until(
            lambda: time.time() - beats()[-1] > MAX_GAP_S + 30,
            STOP_WITHIN_S,
            "the heartbeat stopping after vmalert stopped",
        )
    finally:
        compose("start", "vmalert")
    restarted_at = time.time()
    wait_until(
        lambda: beats()[-1] > restarted_at,
        RESUME_WITHIN_S,
        "the heartbeat coming back after vmalert started again",
    )
