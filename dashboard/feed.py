"""Alertmanager's webhook body -> one feed entry.

Each webhook receiver sits beside a Telegram receiver with the same
routing, grouping and send_resolved, so one webhook call is one Telegram
message (deploy/alertmanager/alertmanager.yml)."""

import time
from typing import Any

from dashboard.jsonish import arr, obj, str_map
from dashboard.store import Notification

MAX_ALERTS = 50
MAX_TEXT = 2000


class BadPayload(ValueError):
    pass


def _alert(raw: object) -> dict[str, Any]:
    a = obj(raw)
    if not a:
        raise BadPayload("an alert is not an object")
    return {
        "status": str(a.get("status", "")),
        "labels": str_map(a.get("labels")),
        "annotations": str_map(a.get("annotations")),
        "startsAt": str(a.get("startsAt", "")),
        "endsAt": str(a.get("endsAt", "")),
    }


def parse(body: object, now: float | None = None) -> Notification:
    b = obj(body)
    if b.get("version") != "4":
        raise BadPayload("not an Alertmanager v4 webhook")
    raw_alerts = arr(b.get("alerts"))
    if not raw_alerts:
        raise BadPayload("no alerts")
    alerts = [_alert(a) for a in raw_alerts[:MAX_ALERTS]]
    status = str(b.get("status", ""))
    common = str_map(b.get("commonLabels"))
    dropped = int(b.get("truncatedAlerts") or 0) + max(0, len(raw_alerts) - MAX_ALERTS)
    payload: dict[str, Any] = {
        "status": status,
        "receiver": str(b.get("receiver", "")),
        "commonLabels": common,
        "alerts": alerts,
        "truncated": dropped,
    }
    search = " ".join(
        [common.get("alertname", ""), common.get("app", ""), common.get("user", "")]
        + [a["annotations"].get("summary", "") for a in alerts]
        + [v for a in alerts for v in a["labels"].values()]
    )
    return Notification(
        received_at=time.time() if now is None else now,
        receiver=payload["receiver"],
        status=status,
        severity=common.get("severity", ""),
        alertname=common.get("alertname", ""),
        app=common.get("app", ""),
        n_alerts=len(alerts),
        search=search[: MAX_TEXT * 4],
        payload=payload,
    )
