"""Where Fern's answers come from (gate/bot.py): the dashboard's state, so a
reply and the page never disagree, and blackbox, to probe an app now."""

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, cast

# The probe the scrape config uses for every app (deploy/victoriametrics/scrape.yml).
MODULE = "http_2xx"


class SourceDown(RuntimeError):
    """A source didn't answer; the message says which, never a secret."""


@dataclass(frozen=True)
class Probe:
    app: str
    up: bool
    code: int | None
    seconds: float | None


def state(url: str) -> dict[str, Any]:
    return _dashboard(url)


def feed(url: str, before: int = 0) -> list[dict[str, Any]]:
    """The dashboard's copy of Fern's messages, newest first: up to 50, those
    before message `before` when given."""
    body = _dashboard(f"{url}?before={before}" if before else url)
    items = body.get("items")
    rows = cast(list[Any], items) if isinstance(items, list) else []
    return [cast(dict[str, Any], r) for r in rows if isinstance(r, dict)]


def traffic(url: str, site: str = "") -> dict[str, Any]:
    """The last 24 h for every site, or one site's detail when given."""
    return _dashboard(f"{url}?{urllib.parse.urlencode({'site': site})}" if site else url)


def logins(url: str, range_name: str) -> list[dict[str, Any]]:
    """The SSH login and sudo messages Fern sent in the range, newest first."""
    body = _dashboard(f"{url}?{urllib.parse.urlencode({'range': range_name})}")
    items = body.get("items")
    rows = cast(list[Any], items) if isinstance(items, list) else []
    return [cast(dict[str, Any], r) for r in rows if isinstance(r, dict)]


def _dashboard(url: str) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            body: Any = json.load(resp)
    except Exception as e:  # noqa: BLE001
        raise SourceDown(f"the dashboard didn't answer ({type(e).__name__})") from None
    if not isinstance(body, dict):
        raise SourceDown("the dashboard gave an odd answer")
    return cast(dict[str, Any], body)


def parse_probe(app: str, text: str) -> Probe:
    """blackbox answers in the Prometheus text format: one `name value` a line."""
    values: dict[str, float] = {}
    for line in text.splitlines():
        if line.startswith("#") or " " not in line:
            continue
        name, _, value = line.rpartition(" ")
        try:
            values[name] = float(value)
        except ValueError:
            continue
    code = values.get("probe_http_status_code")
    return Probe(
        app=app,
        up=values.get("probe_success") == 1,
        code=int(code) if code else None,
        seconds=values.get("probe_duration_seconds"),
    )


def probe(blackbox_url: str, app: str, target: str) -> Probe:
    query = urllib.parse.urlencode({"module": MODULE, "target": target})
    try:
        with urllib.request.urlopen(f"{blackbox_url}/probe?{query}", timeout=15) as resp:
            return parse_probe(app, resp.read().decode())
    except Exception as e:  # noqa: BLE001
        raise SourceDown(f"the prober didn't answer ({type(e).__name__})") from None
