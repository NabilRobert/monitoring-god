"""The gate's state, in one SQLite file: the current login (digests only)
and the sessions signed in with it."""

import sqlite3
import threading
from dataclasses import astuple, dataclass
from pathlib import Path

# A session ends when the login rotates, and in any case after this long.
SESSION_MAX_S = 26 * 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS credentials (
    id INTEGER PRIMARY KEY,
    user_digest TEXT NOT NULL,
    pass_digest TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at REAL NOT NULL,
    rotate_after REAL NOT NULL,
    message_id INTEGER
);
CREATE TABLE IF NOT EXISTS sessions (
    token_digest TEXT PRIMARY KEY,
    cred_id INTEGER NOT NULL,
    created_at REAL NOT NULL
);
"""


@dataclass(frozen=True)
class NewLogin:
    user_digest: str
    pass_digest: str
    salt: str
    created_at: float
    rotate_after: float
    # The Telegram message that carried it, deleted at the next rotation.
    message_id: int | None


@dataclass(frozen=True)
class Credentials(NewLogin):
    id: int


class Store:
    def __init__(self, path: Path) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def active_credentials(self) -> Credentials | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM credentials ORDER BY id DESC LIMIT 1").fetchone()
        return Credentials(**dict(row)) if row else None

    def activate_credentials(self, login: NewLogin) -> int:
        """Make a new login the only valid one: earlier logins and every session end."""
        with self._lock:
            self._db.execute("BEGIN")
            self._db.execute("DELETE FROM credentials")
            self._db.execute("DELETE FROM sessions")
            cur = self._db.execute(
                "INSERT INTO credentials (user_digest, pass_digest, salt, created_at,"
                " rotate_after, message_id) VALUES (?, ?, ?, ?, ?, ?)",
                astuple(login),
            )
            self._db.execute("COMMIT")
            return cur.lastrowid or 0

    def add_session(self, token_digest: str, cred_id: int, now: float) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO sessions (token_digest, cred_id, created_at) VALUES (?, ?, ?)",
                (token_digest, cred_id, now),
            )

    def session_valid(self, token_digest: str, now: float) -> bool:
        """A session counts only while the login it was signed in with is current."""
        with self._lock:
            row = self._db.execute(
                "SELECT s.created_at FROM sessions s JOIN credentials c ON c.id = s.cred_id"
                " WHERE s.token_digest = ?",
                (token_digest,),
            ).fetchone()
        return row is not None and now - row["created_at"] < SESSION_MAX_S

    def remove_session(self, token_digest: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE token_digest = ?", (token_digest,))
