"""The Telegram chat that receives the alerts, with the same bot.

Only the gate's own messages (the daily login, a sign-in note) and Fern's
answers to Arthur's commands (gate/bot.py) go this way. Alerts still go
only through Alertmanager (ADR-001); ADR-014 says why the login doesn't.

Every message goes to the one configured chat: nothing here can write to
anyone else.

Fern can have her own bot (ADR-016): when `fern_bot_token` is among the
secrets, the gate speaks through it (the login, the sign-in notes, the
answers to commands) and Alertmanager keeps the shared one for alerts."""

import json
import urllib.request
from pathlib import Path
from typing import Any, cast

# The shared bot (Alertmanager's, and Juku's), and Fern's own if she has one.
SHARED_TOKEN = "telegram_bot_token"
FERN_TOKEN = "fern_bot_token"

# A row of buttons under a message: (label, tag sent back when tapped).
Buttons = list[list[tuple[str, str]]]


class TelegramError(RuntimeError):
    pass


def keyboard(buttons: Buttons) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": tag} for label, tag in row] for row in buttons
        ]
    }


def token_file(secrets_dir: Path) -> str:
    """Fern's own bot when its token is there, else the shared one. Chosen
    once, at start: a poller's offset belongs to one bot."""
    return FERN_TOKEN if (secrets_dir / FERN_TOKEN).is_file() else SHARED_TOKEN


class Telegram:
    def __init__(self, api_url: str, secrets_dir: Path, token: str = SHARED_TOKEN) -> None:
        self._api_url = api_url
        self._secrets_dir = secrets_dir
        self._token = token

    def chat_id(self) -> str:
        return (self._secrets_dir / "telegram_chat_id").read_text().strip()

    def _call(
        self, method: str, body: dict[str, Any], *, to_chat: bool = True, timeout: float = 10
    ) -> Any:
        token = (self._secrets_dir / self._token).read_text().strip()
        payload = {"chat_id": self.chat_id(), **body} if to_chat else body
        req = urllib.request.Request(
            f"{self._api_url}/bot{token}/{method}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                answer: Any = json.load(resp)
        except Exception as e:  # noqa: BLE001
            # Never let the URL (it holds the token) reach a log.
            raise TelegramError(f"{method} failed: {type(e).__name__}") from None
        reply = cast(dict[str, Any], answer) if isinstance(answer, dict) else {}
        if not reply.get("ok"):
            raise TelegramError(f"{method} was refused")
        return reply.get("result")

    def send(self, html: str, *, silent: bool = True, buttons: Buttons | None = None) -> int:
        body: dict[str, Any] = {
            "text": html,
            "parse_mode": "HTML",
            "disable_notification": silent,
            "link_preview_options": {"is_disabled": True},
        }
        if buttons:
            body["reply_markup"] = keyboard(buttons)
        result = self._call("sendMessage", body)
        try:
            return int(result["message_id"])
        except TypeError, KeyError, ValueError:
            raise TelegramError("sendMessage gave no message id") from None

    def edit(self, message_id: int, html: str, buttons: Buttons | None = None) -> None:
        """Replaces a message's text and buttons, in place."""
        self._call(
            "editMessageText",
            {
                "message_id": message_id,
                "text": html,
                "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": True},
                "reply_markup": keyboard(buttons or []),
            },
        )

    def pin(self, message_id: int) -> None:
        """Pins quietly. Deleting the message later takes its pin with it."""
        self._call("pinChatMessage", {"message_id": message_id, "disable_notification": True})

    def delete(self, message_id: int) -> None:
        self._call("deleteMessage", {"message_id": message_id})

    def updates(self, offset: int, wait_s: int) -> list[dict[str, Any]]:
        """New messages and button taps, waiting up to `wait_s` for one
        (long polling). Telegram forgets every update before `offset`."""
        result = self._call(
            "getUpdates",
            {"offset": offset, "timeout": wait_s, "allowed_updates": ["message", "callback_query"]},
            to_chat=False,
            timeout=wait_s + 15,
        )
        rows = cast(list[Any], result) if isinstance(result, list) else []
        return [cast(dict[str, Any], r) for r in rows if isinstance(r, dict)]

    def answer_tap(self, tap_id: str, note: str = "") -> None:
        """Stops a tapped button's spinner, with a short note if given."""
        body: dict[str, Any] = {"callback_query_id": tap_id}
        if note:
            body["text"] = note
        self._call("answerCallbackQuery", body, to_chat=False)

    def clear_commands(self) -> None:
        """Takes this bot's `/` menu out of this chat only."""
        self._call(
            "deleteMyCommands",
            {"scope": {"type": "chat", "chat_id": self.chat_id()}},
            to_chat=False,
        )

    def set_commands(self, commands: list[tuple[str, str]]) -> None:
        """The `/` menu, shown in this chat only: nobody else sees it."""
        self._call(
            "setMyCommands",
            {
                "commands": [{"command": c, "description": d} for c, d in commands],
                "scope": {"type": "chat", "chat_id": self.chat_id()},
            },
            to_chat=False,
        )
