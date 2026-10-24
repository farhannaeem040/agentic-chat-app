"""Integration fixtures: a separate test database on the Compose server (FR-027).

The development database is never read or changed.
"""

from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import create_engine, delete
from sqlalchemy.pool import NullPool

from app.core.config import Settings, load_settings
from app.db.migrate import run_migrations
from app.db.models import DEV_USER_ID, Message, Thread, User
from app.main import create_app


def _maintenance_connection(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname="postgres",
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        autocommit=True,
    )


def drop_database(settings: Settings, name: str) -> None:
    with _maintenance_connection(settings) as connection:
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def recreate_database(settings: Settings, name: str) -> Settings:
    """Drop and create database `name`, migrate it, and return settings pointing at it."""
    drop_database(settings, name)
    with _maintenance_connection(settings) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    database_settings = settings.model_copy(update={"postgres_db": name})
    run_migrations(database_settings)
    return database_settings


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    development = load_settings()
    test_name = f"{development.postgres_db}_test"
    if test_name == development.postgres_db:
        pytest.fail("The test database name must differ from the development database name.")
    return development.model_copy(update={"postgres_db": test_name})


@pytest.fixture(scope="session")
def test_database(test_settings: Settings) -> Settings:
    return recreate_database(test_settings, test_settings.postgres_db)


@pytest.fixture(autouse=True)
def clean_tables(test_database: Settings) -> Iterator[None]:
    """After each test, empty the tables but keep the development user."""
    yield
    engine = create_engine(test_database.sync_database_url, poolclass=NullPool)
    with engine.begin() as connection:  # one transaction, committed at the end of the block
        connection.execute(delete(Message))
        connection.execute(delete(Thread))
        connection.execute(delete(User).where(User.id != DEV_USER_ID))
    engine.dispose()


@pytest.fixture
def client(test_database: Settings) -> Iterator[TestClient]:
    # Used as a context manager so the app's lifespan (engine start and stop) runs.
    with TestClient(create_app(test_database)) as test_client:
        yield test_client
