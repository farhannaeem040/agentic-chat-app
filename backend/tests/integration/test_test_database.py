"""Integration tests run on their own database, never the development one (FR-027)."""

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.core.config import Settings, load_settings


def test_test_database_is_separate(test_settings: Settings) -> None:
    """The test database name ends in _test and differs from the dev one. Input: POSTGRES_DB=chatapp -> chatapp_test."""
    assert test_settings.postgres_db.endswith("_test")
    assert test_settings.postgres_db != load_settings().postgres_db


def test_connections_land_in_the_test_database(test_database: Settings) -> None:
    """A connection from the test settings is really in the test database. Input: SELECT current_database()."""
    engine = create_engine(test_database.sync_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        name = connection.execute(text("SELECT current_database()")).scalar_one()
    engine.dispose()

    assert name == test_database.postgres_db
