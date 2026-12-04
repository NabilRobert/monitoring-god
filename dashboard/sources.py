"""Reading the stack: VictoriaMetrics, Alertmanager, vmalert, and the host
collector's file. Only fixed queries: the browser never sends PromQL."""

import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, cast

from dashboard.jsonish import obj, str_map

TIMEOUT_S = 5
Labels = dict[str, str]


class SourceError(RuntimeError):
    pass


def get_json(url: str) -> Any:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as resp:
            return json.load(resp)
    except Exception as e:  # noqa: BLE001
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: {type(e).__name__}") from None


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as resp:
            return 200 <= resp.status < 300
    except Exception:  # noqa: BLE001
        return False


def _number(raw: Any) -> float | None:
    try:
        v = float(raw)
    except TypeError, ValueError:
        return None
    return v if math.isfinite(v) else None


class VictoriaMetrics:
    def __init__(self, url: str) -> None:
        self._url = url

    def _data(self, path: str, params: dict[str, str]) -> list[Any]:
        body = get_json(f"{self._url}{path}?{urllib.parse.urlencode(params)}")
        try:
            result: list[Any] = body["data"]["result"]
        except TypeError, KeyError:
            raise SourceError("victoriametrics: unexpected answer") from None
        return result

    def instant(self, query: str) -> list[tuple[Labels, float]]:
        out: list[tuple[Labels, float]] = []
        for r in self._data("/api/v1/query", {"query": query}):
            v = _number(r["value"][1])
            if v is not None:
                out.append(({k: str(x) for k, x in r["metric"].items()}, v))
        return out

    def scalar(self, query: str) -> float | None:
        rows = self.instant(query)
        return rows[0][1] if rows else None

    def series(
        self, query: str, *, hours: float = 24, step_s: int = 600, now: float | None = None
    ) -> list[tuple[Labels, list[tuple[float, float]]]]:
        end = time.time() if now is None else now
        params = {
            "query": query,
            "start": str(end - hours * 3600),
            "end": str(end),
            "step": f"{step_s}s",
        }
        out: list[tuple[Labels, list[tuple[float, float]]]] = []
        for r in self._data("/api/v1/query_range", params):
            points = [(float(t), v) for t, raw in r["values"] if (v := _number(raw)) is not None]
            out.append(({k: str(x) for k, x in r["metric"].items()}, points))
        return out


def active_alerts(am_url: str) -> list[dict[str, Any]]:
    body = get_json(f"{am_url}/api/v2/alerts?active=true&silenced=true&inhibited=true")
    if not isinstance(body, list):
        raise SourceError("alertmanager: unexpected answer")
    alerts: list[dict[str, Any]] = []
    for a in map(obj, cast(list[object], body)):
        annotations = str_map(a.get("annotations"))
        status = obj(a.get("status"))
        alerts.append(
            {
                "fingerprint": str(a.get("fingerprint", "")),
                "labels": str_map(a.get("labels")),
                "summary": annotations.get("summary", ""),
                "runbook": annotations.get("runbook_url", ""),
                "startsAt": str(a.get("startsAt", "")),
                "muted": bool(status.get("silencedBy") or status.get("inhibitedBy")),
            }
        )
    return alerts


def host_state(path: Path) -> dict[str, Any] | None:
    """The host collector's last report (dashboard/collect_host.py), or None."""
    try:
        body = obj(json.loads(path.read_text()))
    except OSError, ValueError:
        return None
    return body or None
