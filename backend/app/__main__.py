"""Entry point: `python -m app`. Reads top to bottom, like Program.cs.

Nothing is served until settings are valid, the database answers and migrations succeed.
"""

import logging
import sys

import uvicorn

from app.core.config import Settings, load_settings
from app.core.logging import log_startup_warnings, setup_logging
from app.db.migrate import run_migrations
from app.db.session import wait_for_database
from app.main import create_app

logger = logging.getLogger("app.startup")


def run(settings: Settings) -> int:
    """Start the backend and return the process exit code."""
    setup_logging(settings)
    log_startup_warnings(settings)

    if not wait_for_database(settings):
        details = {
            "host": settings.postgres_host,
            "port": settings.postgres_port,
            "waited_seconds": settings.db_startup_wait_seconds,
        }
        logger.error("database unreachable", extra={"data": details})
        return 1

    try:
        run_migrations(settings)
    except Exception:
        return 1  # run_migrations has already logged "migration failed"

    uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, log_config=None, access_log=False)
    return 0


def main() -> None:
    sys.exit(run(load_settings()))


if __name__ == "__main__":
    main()
