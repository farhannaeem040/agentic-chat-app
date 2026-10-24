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
    config = Config(str(ALEMBIC_INI))
    # attributes, not set_main_option: the ini parser would choke on a '%' in the password.
    config.attributes["database_url"] = settings.sync_database_url
    return config


def run_migrations(settings: Settings) -> None:
    config = alembic_config(settings)
    try:
        command.upgrade(config, "head")  # like dotnet ef database update
    except Exception:
        logger.error("migration failed", exc_info=True)
        raise
    revision = ScriptDirectory.from_config(config).get_current_head()
    logger.info("migrations complete", extra={"data": {"revision": revision}})
