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
    """Start the backend and return the process exit code.

    Workflow:
        1. Set up JSON logging, then warn if LOG_LEVEL is DEBUG.
        2. Wait up to DB_STARTUP_WAIT_SECONDS for the database. If it never answers, log
           "database unreachable" with host and port (never the password) and return 1.
        3. Apply migrations. If one fails, return 1 (run_migrations has logged "migration failed").
        4. Serve the app with uvicorn on 0.0.0.0:8000 until stopped, then return 0.

    Input: valid settings, for example Settings(postgres_host="db", postgres_port=5432, ...).
    Output: 0 after a normal stop, 1 when startup fails.

    Sample request (once serving; Compose maps port 8090 on the host to 8000 here):
        GET /readyz HTTP/1.1
        Host: localhost:8090

    Sample response (200):
        { "status": "ready", "checks": { "database": "ok" } }

    Sample log line when the database never answers (exit code 1):
        {"ts": "2026-10-24T09:00:00.000Z", "level": "ERROR", "logger": "app.startup",
         "message": "database unreachable", "host": "db", "port": 5432, "waited_seconds": 30, ...}
    """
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
    """Read settings from the environment and exit with run()'s code.

    Workflow:
        1. load_settings() reads the environment; on a bad value it prints, for example,
           "  POSTGRES_PORT: must be between 1 and 65535" and exits with code 1.
        2. run(settings) starts the backend; its return value becomes the exit code.

    Sample: `python -m app` in the container. Sample result: the server listens on port 8000, or exit code 1.
    """
    sys.exit(run(load_settings()))


if __name__ == "__main__":
    main()
