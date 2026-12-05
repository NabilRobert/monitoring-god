"""Sending to the Telegram chat that receives the alerts, with the same bot.

Only the gate's own messages (the daily login, a sign-in note) go this
way. Alerts still go only through Alertmanager (ADR-001); ADR-014 says why
the login doesn't."""

import json
import urllib.request
from pathlib import Path
from typing import Any, cast


class TelegramError(RuntimeError):
    pass


class Telegram:
    def __init__(self, api_url: str, secrets_dir: Path) -> None:
        self._api_url = api_url
        self._secrets_dir = secrets_dir

    def _call(self, method: str, body: dict[str, Any]) -> Any:
        token = (self._secrets_dir / "telegram_bot_token").read_text().strip()
        chat_id = (self._secrets_dir / "telegram_chat_id").read_text().strip()
        req = urllib.request.Request(
            f"{self._api_url}/bot{token}/{method}",
            data=json.dumps({"chat_id": chat_id, **body}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                answer: Any = json.load(resp)
        except Exception as e:  # noqa: BLE001
            # Never let the URL (it holds the token) reach a log.
            raise TelegramError(f"{method} failed: {type(e).__name__}") from None
        reply = cast(dict[str, Any], answer) if isinstance(answer, dict) else {}
        if not reply.get("ok"):
            raise TelegramError(f"{method} was refused")
        return reply.get("result")

    def send(self, html: str, *, silent: bool = True) -> int:
        result = self._call(
            "sendMessage",
            {
                "text": html,
                "parse_mode": "HTML",
                "disable_notification": silent,
                "link_preview_options": {"is_disabled": True},
            },
        )
        try:
            return int(result["message_id"])
        except TypeError, KeyError, ValueError:
            raise TelegramError("sendMessage gave no message id") from None

    def pin(self, message_id: int) -> None:
        """Pins quietly. Deleting the message later takes its pin with it."""
        self._call("pinChatMessage", {"message_id": message_id, "disable_notification": True})

    def delete(self, message_id: int) -> None:
        self._call("deleteMessage", {"message_id": message_id})
