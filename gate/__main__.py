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
from gate.telegram import FERN_TOKEN, SHARED_TOKEN, Telegram, TelegramError, token_file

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
    token = token_file(settings.secrets_dir)
    telegram = Telegram(settings.telegram_api_url, settings.secrets_dir, token)
    delivery: Delivery = (
        TelegramDelivery(telegram, settings) if settings.deliver == "telegram" else LogDelivery()
    )
    auth = Auth(store, delivery, settings)
    if command == "rotate":
        return 0 if auth.tick(force=True) else 1
    b = config.load_bot()

    def listener(alive_file: Path | None) -> bot.Bot:
        cfg = bot.BotConfig(
            tz=settings.tz,
            owner_id=b.owner_id,
            login_every_s=b.login_every_s,
            alive_file=alive_file,
        )
        return bot.Bot(telegram, auth, bot.live_sources(b), cfg)

    if command == "serve":
        if b.listen:
            whose = "her own bot" if token == FERN_TOKEN else "the shared bot"
            logging.getLogger("fern").info("Fern listens through %s", whose)
            if token == FERN_TOKEN:
                _clear_shared_menu(settings.telegram_api_url, settings.secrets_dir)
            threading.Thread(target=bot.supervise, args=(listener(None),), daemon=True).start()
        serve(auth, settings)
        return 0
    if command == "bot":
        listener(ALIVE_FILE).run_forever()
        return 0
    print(__doc__, file=sys.stderr)
    return 2


def _clear_shared_menu(api_url: str, secrets_dir: Path) -> None:
    """With her own bot, Fern answers only there: the shared bot's chat
    shouldn't keep offering her commands. Only this chat's menu goes."""
    try:
        Telegram(api_url, secrets_dir, SHARED_TOKEN).clear_commands()
    except (TelegramError, OSError) as e:
        logging.getLogger("fern").warning("could not clear the shared bot's menu: %s", e)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
