"""The migrations and their repeatability (001: FR-023, FR-024, FR-026; 002: revision 0002). Rules: data-model.md."""

import shutil
import textwrap
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.migrate import alembic_config, run_migrations
from app.db.models import DEV_USER_ID, Base
from tests.integration.conftest import drop_database, recreate_database

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
EXPRESSION_INDEX = "ux_users_login_identifier_lower"
HEAD_REVISION = "0002"

FAILING_REVISION = """
    import sqlalchemy as sa
    from alembic import op

    revision = "9999"
    down_revision = "0002"
    branch_labels = None
    depends_on = None


    def upgrade() -> None:
        op.create_table("should_not_exist", sa.Column("id", sa.Integer, primary_key=True))
        op.execute("SELECT 1/0")


    def downgrade() -> None:
        pass
"""


def query_one(settings: Settings, sql: str) -> object:
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        value = connection.execute(text(sql)).scalar_one()
    engine.dispose()
    return value


def table_names(settings: Settings) -> set[str]:
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    names = set(inspect(engine).get_table_names())
    engine.dispose()
    return names


def test_first_migration_creates_the_tables(test_database: Settings) -> None:
    """Revision 0001 creates users, threads and messages. Input: a freshly migrated test database."""
    assert {"users", "threads", "messages", "alembic_version"} <= table_names(test_database)
    assert query_one(test_database, "SELECT version_num FROM alembic_version") == HEAD_REVISION


def test_first_migration_inserts_the_development_user(test_database: Settings) -> None:
    """Revision 0001 inserts exactly one user, "dev". Input: SELECT id, login_identifier, display_name FROM users."""
    engine = create_engine(test_database.sync_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT id, login_identifier, display_name FROM users")).all()
    engine.dispose()

    assert rows == [(uuid.UUID("00000000-0000-0000-0000-000000000001"), "dev", "Development User")]
    assert rows[0][0] == DEV_USER_ID


def test_running_migrations_again_changes_nothing(test_database: Settings) -> None:
    """A second run_migrations keeps the head revision and one user. Input: run_migrations on a migrated database."""
    run_migrations(test_database)

    assert query_one(test_database, "SELECT version_num FROM alembic_version") == HEAD_REVISION
    assert query_one(test_database, "SELECT count(*) FROM users") == 1


def skip_expression_indexes(obj: object, name: str | None, type_: str, reflected: bool, compare_to: object) -> bool:
    # Alembic cannot compare expression-based indexes reliably; the DEV/dev test in test_schema_rules proves it.
    return not (type_ == "index" and name == EXPRESSION_INDEX)


def test_models_match_the_migrated_database(test_database: Settings) -> None:
    """The models and the migrated schema have no differences. Input: compare_metadata(Base.metadata) on the test DB."""
    engine = create_engine(test_database.sync_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        options = {"compare_server_default": True, "include_object": skip_expression_indexes}
        context = MigrationContext.configure(connection, opts=options)
        differences = compare_metadata(context, Base.metadata)
    engine.dispose()

    assert differences == []


def test_failing_revision_leaves_nothing_behind(test_settings: Settings, tmp_path: Path) -> None:
    """A revision that fails half way is rolled back fully. Input: revision 9999 that creates a table, then 1/0."""
    scripts = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, scripts, ignore=shutil.ignore_patterns("__pycache__"))
    (scripts / "versions" / "9999_fail.py").write_text(textwrap.dedent(FAILING_REVISION), encoding="utf-8")
    scratch_name = f"{test_settings.postgres_db}_scratch"
    scratch = recreate_database(test_settings, scratch_name)
    try:
        config = alembic_config(scratch)
        config.set_main_option("script_location", str(scripts))

        with pytest.raises(Exception, match="division by zero"):
            command.upgrade(config, "head")

        assert "should_not_exist" not in table_names(scratch)
        assert query_one(scratch, "SELECT version_num FROM alembic_version") == HEAD_REVISION
    finally:
        drop_database(test_settings, scratch_name)


def test_revision_0002_fills_owner_and_seq_for_existing_rows(test_settings: Settings) -> None:
    """Revision 0002 gives old messages their thread's owner and a seq in insert order.

    Input: a database migrated to 0001 only, one thread with a user and an assistant message, then upgrade to head.
    """
    scratch_name = f"{test_settings.postgres_db}_scratch_0002"
    drop_database(test_settings, scratch_name)
    scratch = recreate_database(test_settings, scratch_name, revision="0001")
    try:
        engine = create_engine(scratch.sync_database_url, poolclass=NullPool)
        thread_id = uuid.uuid4()
        with engine.begin() as connection:  # one transaction, committed at the end of the block
            connection.execute(
                text("INSERT INTO threads (id, owner_id) VALUES (:id, :owner)"), {"id": thread_id, "owner": DEV_USER_ID}
            )
            for role in ["user", "assistant"]:
                connection.execute(
                    text("INSERT INTO messages (id, thread_id, role) VALUES (:id, :thread, :role)"),
                    {"id": uuid.uuid4(), "thread": thread_id, "role": role},
                )

        run_migrations(scratch)

        with engine.connect() as connection:
            rows = connection.execute(text("SELECT role, owner_id, seq FROM messages ORDER BY seq")).all()
        engine.dispose()

        assert [row.role for row in rows] == ["user", "assistant"]
        assert [row.owner_id for row in rows] == [DEV_USER_ID, DEV_USER_ID]
        assert rows[0].seq < rows[1].seq
    finally:
        drop_database(test_settings, scratch_name)
