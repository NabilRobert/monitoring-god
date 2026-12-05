"""`python -m gate serve` runs the gate, and Fern's listener for Arthur's
commands in a thread (gate/bot.py; FERN_LISTEN=false leaves it out);
`python -m gate rotate` sends a new login now and signs everyone out
(docker compose exec gate python -m gate rotate);
`python -m gate bot` runs the listener alone, should it move back to its
own container, and `python -m gate alive` is then its healthcheck."""

import logging
import sys
import threading
from pathlib import Path

from gate import bot, config
from gate.auth import Auth, Delivery, LogDelivery, TelegramDelivery
from gate.server import serve
from gate.store import Store
from gate.telegram import Telegram
from gate.transcript import DashboardTranscript, NoTranscript, Transcript

# Written by the listener after each poll; /tmp is a tmpfs in deploy/compose.yaml.
ALIVE_FILE = Path("/tmp/fern-alive")


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "serve"
    if command == "alive":
        return 0 if bot.alive(ALIVE_FILE) else 1
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = config.load()
    store = Store(settings.db_path)
    copy: Transcript = (
        DashboardTranscript(settings.chat_log_url) if settings.chat_log_url else NoTranscript()
    )
    telegram = Telegram(settings.telegram_api_url, settings.secrets_dir, copy)
    delivery: Delivery = (
        TelegramDelivery(telegram, settings) if settings.deliver == "telegram" else LogDelivery()
    )
    auth = Auth(store, delivery, settings, copy)
    if command == "rotate":
        rotated = auth.tick(force=True)
        if isinstance(copy, DashboardTranscript):
            copy.flush()
        return 0 if rotated else 1
    b = config.load_bot()

    def listener(alive_file: Path | None) -> bot.Bot:
        cfg = bot.BotConfig(
            tz=settings.tz,
            owner_id=b.owner_id,
            login_every_s=b.login_every_s,
            alive_file=alive_file,
            notes=copy,
        )
        return bot.Bot(telegram, auth, bot.live_sources(b), cfg)

    if command == "serve":
        if b.listen:
            logging.getLogger("fern").info("Fern listens through the shared bot")
            threading.Thread(target=bot.supervise, args=(listener(None),), daemon=True).start()
        serve(auth, settings)
        return 0
    if command == "bot":
        listener(ALIVE_FILE).run_forever()
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
