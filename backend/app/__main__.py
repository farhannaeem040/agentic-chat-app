"""Entry point: `python -m app`. Reads top to bottom, like Program.cs.

Nothing is served until settings are valid, the database answers and migrations succeed.
"""

import logging
import sys

import uvicorn

from app.core.config import Settings, load_settings
from app.core.logging import log_startup_warnings, setup_logging
from app.db.migrate import run_migrations
from app.db.repair import repair_interrupted_messages
from app.db.session import wait_for_database
from app.llm.config import check_model_config_or_exit, load_model_config
from app.main import create_app

logger = logging.getLogger("app.startup")


def run(settings: Settings) -> int:
    """Start the backend and return the process exit code.

    Workflow:
        1. Set up JSON logging, then warn if LOG_LEVEL is DEBUG.
        2. Log "model provider" with the provider and model names (002 SC-001). main() has already checked the
           model configuration, so reading it here cannot fail.
        3. Wait up to DB_STARTUP_WAIT_SECONDS for the database. If it never answers, log
           "database unreachable" with host and port (never the password) and return 1.
        4. Apply migrations. If one fails, return 1 (run_migrations has logged "migration failed").
        5. Mark answers the previous process left in status streaming as error, keeping their text, and log
           "interrupted runs repaired" with the count (002 FR-024). If the repair fails, log
           "interrupted runs repair failed" and return 1.
        6. Serve the app with uvicorn on 0.0.0.0:8000 until stopped, then return 0. The tracing WARNING, if
           tracing is on, is logged as the app starts (apply_tracing_setting in create_app's lifespan).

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
    log_model_provider(settings)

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

    try:
        repaired = repair_interrupted_messages(settings)  # answers left streaming by the previous process
    except Exception:  # for example the database went away right after the migrations
        logger.error("interrupted runs repair failed", exc_info=True)
        return 1
    logger.info("interrupted runs repaired", extra={"data": {"count": repaired}})  # {"count": 0} on a clean stop

    uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, log_config=None, access_log=False)
    return 0


def log_model_provider(settings: Settings) -> None:
    """Log which provider and models this run uses, at INFO (002 SC-001). Names only, never a key.

    Input: the settings, for example with llm_provider="ollama". Output: none; one line such as
    {"message": "model provider", "provider": "ollama", "main_model": "qwen3.5:4b", "small_model": "qwen3.5:4b",
     "base_url": "http://host.docker.internal:11434"}.
    """
    config = load_model_config(settings)  # checked by main() already; this also registers the key for masking
    details = {
        "provider": config.provider,
        "main_model": config.entry.main,
        "small_model": config.entry.small,
        "base_url": config.base_url,
    }
    logger.info("model provider", extra={"data": details})


def main() -> None:
    """Read settings and the model configuration, then exit with run()'s code.

    Workflow:
        1. load_settings() reads the environment; on a bad value it prints, for example,
           "  POSTGRES_PORT: must be between 1 and 65535" and exits with code 1.
        2. check_model_config_or_exit() reads backend/config/models.yaml and the selected provider's key; on a
           problem it prints, for example, "  OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)" and exits
           with code 1. Nothing is logged or contacted before this check (002 FR-003).
        3. run(settings) starts the backend; its return value becomes the exit code.

    Sample: `python -m app` in the container. Sample result: the server listens on port 8000, or exit code 1.

    Sample error output (exit code 1):
        Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):
          OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)
    """
    settings = load_settings()
    check_model_config_or_exit(settings)
    sys.exit(run(settings))


if __name__ == "__main__":
    main()
