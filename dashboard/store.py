"""The dashboard's only state, in one SQLite file, kept 30 days: the alert
feed, a copy of every notification Alertmanager sent to Telegram; and the
chat's copy (ADR-017), what the gate saw of Fern's conversation."""

import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FEED_RETENTION_S = 30 * 86400
# The chat's copy keeps at most this many rows, whatever their age, so a
# flood (a stranger writing, failed sign-ins) can't fill the disk.
CHAT_ROWS_MAX = 10_000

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

-- seq grows with every row written or changed, so the page asks only for
-- what changed since it last looked (an edit, a deletion, a new row).
CREATE TABLE IF NOT EXISTS chat (
    id INTEGER PRIMARY KEY,
    seq INTEGER NOT NULL,
    at REAL NOT NULL,
    type TEXT NOT NULL,
    message_id INTEGER,
    body TEXT NOT NULL,
    edited INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS chat_time ON chat (at);
CREATE INDEX IF NOT EXISTS chat_seq ON chat (seq);
CREATE INDEX IF NOT EXISTS chat_message ON chat (message_id);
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
        self._seq = int(self._db.execute("SELECT COALESCE(MAX(seq), 0) FROM chat").fetchone()[0])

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

    # ---- The chat's copy (ADR-017) ----

    def add_chat(self, events: list[dict[str, Any]], now: float | None = None) -> None:
        """Events as dashboard/chat.py checked them: new rows, and edits and
        deletions of Fern's messages by their Telegram message id."""
        now = time.time() if now is None else now
        with self._lock:
            self._db.execute("BEGIN")
            for e in events:
                self._seq += 1
                if e["type"] in ("edit", "delete"):
                    self._change(e, self._seq)
                    continue
                body = {k: v for k, v in e.items() if k not in ("type", "at", "message_id")}
                self._db.execute(
                    "INSERT INTO chat (seq, at, type, message_id, body) VALUES (?, ?, ?, ?, ?)",
                    (self._seq, e["at"], e["type"], e.get("message_id"), json.dumps(body)),
                )
            self._db.execute("DELETE FROM chat WHERE at < ?", (now - FEED_RETENTION_S,))
            self._db.execute(
                "DELETE FROM chat WHERE id <= (SELECT id FROM chat ORDER BY id DESC"
                " LIMIT 1 OFFSET ?)",
                (CHAT_ROWS_MAX,),
            )
            self._db.execute("COMMIT")

    def _change(self, e: dict[str, Any], seq: int) -> None:
        """The newest of Fern's messages with that id; one sent before the
        copy began isn't there, and the change is dropped."""
        target = (
            "(SELECT id FROM chat WHERE type = 'fern' AND message_id = ? ORDER BY id DESC LIMIT 1)"
        )
        if e["type"] == "delete":
            self._db.execute(
                f"UPDATE chat SET deleted = 1, seq = ? WHERE id = {target}", (seq, e["message_id"])
            )
            return
        body = json.dumps({"blocks": e["blocks"], "buttons": e["buttons"]})
        self._db.execute(
            f"UPDATE chat SET body = ?, edited = 1, seq = ? WHERE id = {target}",
            (body, seq, e["message_id"]),
        )

    @staticmethod
    def _chat_item(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "key": f"c{r['id']}",
            "at": r["at"],
            "type": r["type"],
            "edited": bool(r["edited"]),
            "deleted": bool(r["deleted"]),
            **json.loads(r["body"]),
        }

    @staticmethod
    def _alert_item(r: sqlite3.Row) -> dict[str, Any]:
        message = {"id": r["id"], "received_at": r["received_at"], **json.loads(r["payload"])}
        return {"key": f"a{r['id']}", "at": r["received_at"], "type": "alert", "alert": message}

    def chat_before(self, before: float, limit: int) -> list[dict[str, Any]]:
        """The chat's rows and the alerts before a time, each newest first."""
        with self._lock:
            chat = self._db.execute(
                "SELECT * FROM chat WHERE at < ? ORDER BY at DESC, id DESC LIMIT ?", (before, limit)
            ).fetchall()
            alerts = self._db.execute(
                "SELECT id, received_at, payload FROM notifications WHERE received_at < ?"
                " ORDER BY received_at DESC, id DESC LIMIT ?",
                (before, limit),
            ).fetchall()
        return [self._chat_item(r) for r in chat] + [self._alert_item(r) for r in alerts]

    def chat_since(self, seq: int, alert_id: int, limit: int) -> list[dict[str, Any]]:
        """What was written or changed after these cursors."""
        with self._lock:
            chat = self._db.execute(
                "SELECT * FROM chat WHERE seq > ? ORDER BY seq LIMIT ?", (seq, limit)
            ).fetchall()
            alerts = self._db.execute(
                "SELECT id, received_at, payload FROM notifications WHERE id > ?"
                " ORDER BY id LIMIT ?",
                (alert_id, limit),
            ).fetchall()
        return [self._chat_item(r) for r in chat] + [self._alert_item(r) for r in alerts]

    def chat_cursors(self) -> tuple[int, int]:
        """The newest chat seq and alert id: where the page's next look starts."""
        with self._lock:
            row = self._db.execute("SELECT COALESCE(MAX(id), 0) FROM notifications").fetchone()
            return self._seq, int(row[0])
