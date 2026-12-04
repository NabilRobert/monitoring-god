"""`python -m dashboard` runs the dashboard (ADR-014)."""

import logging
import sys

from dashboard import config
from dashboard.server import App, serve
from dashboard.store import Store


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = config.load()
    serve(App(settings, Store(settings.db_path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
