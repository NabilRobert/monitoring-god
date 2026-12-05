"""The dashboard's only state, in one SQLite file: the alert feed, a copy of
every notification Alertmanager sent to Telegram, kept 30 days."""

import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FEED_RETENTION_S = 30 * 86400

SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY,
    received_at REAL NOT NULL,
    receiver TEXT NOT NULL,
    status TEXT NOT NULL,
    severity TEXT NOT NULL,
    alertname TEXT NOT NULL,
    app TEXT NOT NULL,
    n_alerts INTEGER NOT NULL,
    search TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS notifications_time ON notifications (received_at);
"""


@dataclass(frozen=True)
class Notification:
    received_at: float
    receiver: str
    status: str
    severity: str
    alertname: str
    app: str
    n_alerts: int
    search: str
    payload: dict[str, Any]


class Store:
    def __init__(self, path: Path) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def add_notification(self, n: Notification, now: float | None = None) -> int:
        now = time.time() if now is None else now
        with self._lock:
            self._db.execute(
                "DELETE FROM notifications WHERE received_at < ?", (now - FEED_RETENTION_S,)
            )
            cur = self._db.execute(
                "INSERT INTO notifications (received_at, receiver, status, severity, alertname,"
                " app, n_alerts, search, payload) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    n.received_at,
                    n.receiver,
                    n.status,
                    n.severity,
                    n.alertname,
                    n.app,
                    n.n_alerts,
                    n.search.lower(),
                    json.dumps(n.payload),
                ),
            )
            return cur.lastrowid or 0

    def feed(
        self, *, since: float, kind: str = "", query: str = "", before_id: int = 0, limit: int = 50
    ) -> list[dict[str, Any]]:
        where, args = self._feed_filter(since, kind, query)
        if before_id:
            where.append("id < ?")
            args.append(before_id)
        sql = (
            "SELECT id, received_at, payload FROM notifications WHERE "
            + " AND ".join(where)
            + " ORDER BY id DESC LIMIT ?"
        )
        with self._lock:
            rows = self._db.execute(sql, [*args, limit]).fetchall()
        return [
            {"id": r["id"], "received_at": r["received_at"], **json.loads(r["payload"])}
            for r in rows
        ]

    def firing(
        self, *, since: float, alertnames: tuple[str, ...], limit: int = 200
    ) -> list[dict[str, Any]]:
        """Firing notifications of these alerts only, newest first: the SSH
        logins and sudo alerts for Fern's /logins."""
        if not alertnames:
            return []
        marks = ",".join("?" * len(alertnames))
        sql = (
            "SELECT id, received_at, payload FROM notifications"
            f" WHERE received_at >= ? AND status = 'firing' AND alertname IN ({marks})"
            " ORDER BY id DESC LIMIT ?"
        )
        with self._lock:
            rows = self._db.execute(sql, [since, *alertnames, limit]).fetchall()
        return [
            {"id": r["id"], "received_at": r["received_at"], **json.loads(r["payload"])}
            for r in rows
        ]

    def feed_buckets(
        self, *, since: float, bucket_s: int, kind: str = "", query: str = ""
    ) -> list[dict[str, Any]]:
        """Notifications per time bucket, split into page, ticket and resolved."""
        where, args = self._feed_filter(since, kind, query)
        sql = (
            "SELECT CAST((received_at - ?) / ? AS INTEGER) AS b,"
            " SUM(status = 'firing' AND severity = 'page') AS page,"
            " SUM(status = 'firing' AND severity != 'page') AS ticket,"
            " SUM(status = 'resolved') AS resolved"
            " FROM notifications WHERE " + " AND ".join(where) + " GROUP BY b"
        )
        with self._lock:
            rows = self._db.execute(sql, [since, bucket_s, *args]).fetchall()
        return [
            {"bucket": r["b"], "page": r["page"], "ticket": r["ticket"], "resolved": r["resolved"]}
            for r in rows
        ]

    @staticmethod
    def _feed_filter(since: float, kind: str, query: str) -> tuple[list[str], list[Any]]:
        where = ["received_at >= ?"]
        args: list[Any] = [since]
        if kind == "resolved":
            where.append("status = 'resolved'")
        elif kind in ("page", "ticket"):
            where.append("status = 'firing'")
            where.append("severity = ?" if kind == "page" else "severity != ?")
            args.append("page")
        if query:
            escaped = query.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("search LIKE ? ESCAPE '\\'")
            args.append(f"%{escaped}%")
        return where, args
