"""A stand-in for Telegram's Bot API, so the end-to-end test needs no network.

Alertmanager's Telegram receiver is pointed at this server (its `api_url`).
Each sendMessage call is appended to /out/messages.jsonl with the time it
arrived, and answered the way Telegram answers. It also plays the outside
heartbeat check (ADR-015): each POST to /heartbeat is appended to
/out/heartbeats.jsonl.

For Fern's commands (gate/bot.py), getUpdates serves what the test appends
to /out/inbox.jsonl, one update a line, numbered from 1 in order; every
call, with its answer, is appended to /out/calls.jsonl.
"""

import itertools
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

OUT = "/out/messages.jsonl"
HEARTBEATS = "/out/heartbeats.jsonl"
INBOX = "/out/inbox.jsonl"
CALLS = "/out/calls.jsonl"
# getUpdates waits at most this long for an update, whatever it asks.
MAX_WAIT_S = 5
_ids = itertools.count(int(time.time()) % 100_000 * 1000)
_write = threading.Lock()


def inbox(offset: int) -> list[dict[str, Any]]:
    try:
        with open(INBOX) as f:
            rows = [json.loads(row) for row in f if row.strip()]
    except FileNotFoundError:
        return []
    return [{"update_id": i, **row} for i, row in enumerate(rows, 1) if i >= offset]


def updates(body: dict[str, Any]) -> list[dict[str, Any]]:
    deadline = time.time() + min(float(body.get("timeout", 0)), MAX_WAIT_S)
    while True:
        found = inbox(int(body.get("offset", 0)))
        if found or time.time() >= deadline:
            return found
        time.sleep(0.25)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        method = self.path.rsplit("/", 1)[-1]
        if self.path == "/heartbeat":
            with open(HEARTBEATS, "a") as f:
                f.write(json.dumps({"received_at": time.time(), "length": length}) + "\n")
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"OK")
            return
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"unparsed": raw.decode(errors="replace")}
        if method == "sendMessage":
            with open(OUT, "a") as f:
                f.write(json.dumps({"received_at": time.time(), "body": body}) + "\n")
        result: Any = {
            "message_id": next(_ids),
            "date": int(time.time()),
            # Telegram's chat ID is a number; echoing the string Alertmanager
            # sends makes its client reject the reply and send again.
            "chat": {"id": int(body.get("chat_id", 0)), "type": "private"},
            "text": body.get("text", ""),
        }
        if method == "getMe":
            result = {"id": 1, "is_bot": True, "first_name": "stub", "username": "stub_bot"}
        elif method == "getUpdates":
            result = updates(body)
        elif method not in ("sendMessage", "editMessageText"):
            result = True
        if method not in ("getMe", "getUpdates") or result:
            with _write, open(CALLS, "a") as f:
                row = {"received_at": time.time(), "method": method, "body": body, "result": result}
                f.write(json.dumps(row) + "\n")
        payload = json.dumps({"ok": True, "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
