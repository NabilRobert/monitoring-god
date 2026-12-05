"""`python -m gate serve` runs the gate; `python -m gate rotate` sends a new
login now and signs everyone out (docker compose exec gate python -m gate rotate);
`python -m gate bot` runs Fern's listener for Arthur's commands (gate/bot.py);
`python -m gate alive` is its healthcheck."""

import logging
import sys
from pathlib import Path

from gate import bot, config
from gate.auth import Auth, Delivery, LogDelivery, TelegramDelivery
from gate.server import serve
from gate.store import Store
from gate.telegram import Telegram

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
    telegram = Telegram(settings.telegram_api_url, settings.secrets_dir)
    delivery: Delivery = (
        TelegramDelivery(telegram, settings) if settings.deliver == "telegram" else LogDelivery()
    )
    auth = Auth(store, delivery, settings)
    if command == "rotate":
        return 0 if auth.tick(force=True) else 1
    if command == "serve":
        serve(auth, settings)
        return 0
    if command == "bot":
        b = config.load_bot()
        bot.Bot(
            telegram,
            auth,
            bot.live_sources(b.state_url, b.feed_url, b.blackbox_url),
            bot.BotConfig(
                tz=settings.tz,
                owner_id=b.owner_id,
                login_every_s=b.login_every_s,
                alive_file=ALIVE_FILE,
            ),
        ).run_forever()
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
