"""Alembic environment, the short synchronous version.

The database URL comes from Settings (or from run_migrations), never from alembic.ini.
Logging is not configured here, so our JSON logging stays in charge.
"""

from alembic import context
from sqlalchemy import URL, create_engine
from sqlalchemy.pool import NullPool

from app.core.config import load_settings
from app.db.models import Base

config = context.config
target_metadata = Base.metadata


def database_url() -> URL:
    url = config.attributes.get("database_url")
    if isinstance(url, URL):
        return url
    return load_settings().sync_database_url


def run_migrations_online() -> None:
    engine = create_engine(database_url(), poolclass=NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_server_default=True)
        # One transaction for the whole upgrade: PostgreSQL rolls back DDL, so a failure leaves nothing behind.
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise NotImplementedError("Offline (SQL script) migrations are not used.")
run_migrations_online()
