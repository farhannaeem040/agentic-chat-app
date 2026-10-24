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
    """The URL to migrate: the one run_migrations attached, else the one from the environment.

    Output: for example postgresql+psycopg://chatapp:***@db:5432/chatapp, or ..._test from the test fixtures.
    """
    url = config.attributes.get("database_url")  # set by app.db.migrate.alembic_config; None for the alembic CLI
    if isinstance(url, URL):  # called through run_migrations (app startup or tests)
        return url  # postgresql+psycopg://chatapp:***@db:5432/chatapp_test
    return load_settings().sync_database_url  # the alembic CLI: read POSTGRES_* from the environment


def run_migrations_online() -> None:
    """Connect and apply every pending revision inside one transaction.

    Output: none; afterwards alembic_version holds the newest revision, for example "0001".
    If any revision fails, the transaction rolls back and the database is left as it was.
    """
    engine = create_engine(database_url(), poolclass=NullPool)  # NullPool: no connection is kept after we finish
    with engine.connect() as connection:  # one connection for the whole upgrade
        # compare_server_default: autogenerate also notices a changed server default, such as status 'complete'
        context.configure(connection=connection, target_metadata=target_metadata, compare_server_default=True)
        # One transaction for the whole upgrade: PostgreSQL rolls back DDL, so a failure leaves nothing behind.
        with context.begin_transaction():
            context.run_migrations()  # runs upgrade() of each pending revision, for example 0001
    engine.dispose()  # closes the engine


if context.is_offline_mode():  # `alembic upgrade --sql` asks for a SQL script instead of a live upgrade
    raise NotImplementedError("Offline (SQL script) migrations are not used.")
run_migrations_online()  # Alembic imports this file and expects it to run the migrations
