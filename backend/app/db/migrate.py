"""Apply database migrations in code, like `dotnet ef database update` (FR-023)."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.core.config import Settings

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"

logger = logging.getLogger("app.db.migrate")


def alembic_config(settings: Settings) -> Config:
    """The Alembic configuration with our database URL attached.

    Input: the settings, for example with postgres_db="chatapp". Output: a Config for /app/alembic.ini
    whose attributes["database_url"] is postgresql+psycopg://chatapp:***@db:5432/chatapp.
    """
    config = Config(str(ALEMBIC_INI))  # Config("/app/alembic.ini")
    # attributes, not set_main_option: the ini parser would choke on a '%' in the password.
    config.attributes["database_url"] = settings.sync_database_url  # read by migrations/env.py
    return config


def run_migrations(settings: Settings) -> None:
    """Upgrade the database to the newest revision, logging the result.

    Input: the settings. Output: none; logs "migrations complete" with {"revision": "0001"}, or logs
    "migration failed" with the traceback and raises again.
    """
    config = alembic_config(settings)  # Config with database_url = postgresql+psycopg://chatapp:***@db/chatapp
    try:
        command.upgrade(config, "head")  # like dotnet ef database update
    except Exception:  # for example a revision that fails half way; PostgreSQL rolls the whole upgrade back
        logger.error("migration failed", exc_info=True)  # one ERROR line with the masked traceback
        raise  # the caller (app.__main__.run) exits with code 1
    revision = ScriptDirectory.from_config(config).get_current_head()  # revision = "0001"
    logger.info("migrations complete", extra={"data": {"revision": revision}})  # {"revision": "0001"}
