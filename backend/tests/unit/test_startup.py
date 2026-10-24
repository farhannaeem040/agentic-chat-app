"""Startup exit paths: unreachable database and failing migration (FR-001, FR-023)."""

import time

import pytest

import app.__main__ as entry
from app.core.config import Settings
from app.db.session import wait_for_database
from tests.conftest import TEST_PASSWORD, LogLines, make_settings


@pytest.fixture(autouse=True)
def no_server_no_logging_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_called(*args: object, **kwargs: object) -> None:
        pytest.fail("uvicorn.run must not be called when startup fails")

    monkeypatch.setattr(entry.uvicorn, "run", fail_if_called)
    # Keep the log_lines capture handler in place.
    monkeypatch.setattr(entry, "setup_logging", lambda settings: None)


def unreachable_settings() -> Settings:
    return make_settings(postgres_host="127.0.0.1", postgres_port=1, db_startup_wait_seconds=1)


def test_wait_for_database_gives_up_after_the_wait() -> None:
    """wait_for_database returns False soon after the wait. Input: 127.0.0.1:1, DB_STARTUP_WAIT_SECONDS=1."""
    started = time.monotonic()

    assert wait_for_database(unreachable_settings()) is False
    assert time.monotonic() - started < 5


def test_unreachable_database_stops_startup(log_lines: LogLines) -> None:
    """No database: exit code 1 and "database unreachable" without the password. Input: 127.0.0.1:1."""
    assert entry.run(unreachable_settings()) == 1

    errors = [line for line in log_lines() if line["level"] == "ERROR"]
    assert errors[-1]["logger"] == "app.startup"
    assert errors[-1]["message"] == "database unreachable"
    assert errors[-1]["host"] == "127.0.0.1"
    assert errors[-1]["port"] == 1
    assert all(TEST_PASSWORD not in str(line) for line in log_lines())


def test_failing_migration_stops_startup(monkeypatch: pytest.MonkeyPatch, log_lines: LogLines) -> None:
    """A failing migration: exit code 1 and "migration failed". Input: upgrade raises RuntimeError("migration ...")."""

    def broken_upgrade(*args: object, **kwargs: object) -> None:
        raise RuntimeError("migration exploded")

    monkeypatch.setattr(entry, "wait_for_database", lambda settings: True)
    monkeypatch.setattr("alembic.command.upgrade", broken_upgrade)

    assert entry.run(make_settings()) == 1

    errors = [line for line in log_lines() if line["level"] == "ERROR"]
    assert errors[-1]["logger"] == "app.db.migrate"
    assert errors[-1]["message"] == "migration failed"
    assert "exception" in errors[-1]
    assert all(TEST_PASSWORD not in str(line) for line in log_lines())
