"""`python -m gate serve` runs the gate; `python -m gate rotate` sends a new
login now and signs everyone out (docker compose exec gate python -m gate rotate)."""

import logging
import sys

from gate import config
from gate.auth import Auth, Delivery, LogDelivery, TelegramDelivery
from gate.server import serve
from gate.store import Store
from gate.telegram import Telegram


def main(argv: list[str]) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = config.load()
    store = Store(settings.db_path)
    delivery: Delivery = (
        TelegramDelivery(Telegram(settings.telegram_api_url, settings.secrets_dir), settings)
        if settings.deliver == "telegram"
        else LogDelivery()
    )
    auth = Auth(store, delivery, settings)
    command = argv[1] if len(argv) > 1 else "serve"
    if command == "rotate":
        return 0 if auth.tick(force=True) else 1
    if command == "serve":
        serve(auth, settings)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
