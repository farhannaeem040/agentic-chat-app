"""Startup steps and exit paths (001: FR-001, FR-023; 002: FR-003, SC-001)."""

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


def test_bad_model_configuration_stops_before_anything_else(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """main() exits 1 with the key named, before logging or the database (FR-003).

    Input: LLM_PROVIDER=openai with OPENAI_API_KEY empty.
    """
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "")

    def fail_if_called(settings: Settings) -> int:
        pytest.fail("run() must not start when the model configuration is invalid")

    monkeypatch.setattr(entry, "run", fail_if_called)

    with pytest.raises(SystemExit) as exit_info:
        entry.main()

    assert exit_info.value.code == 1
    error = capsys.readouterr().err
    assert error.startswith("Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):")
    assert "  OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)" in error


def test_startup_logs_the_provider_and_models(monkeypatch: pytest.MonkeyPatch, log_lines: LogLines) -> None:
    """run() logs "model provider" at INFO before it waits for the database (SC-001).

    Input: LLM_PROVIDER=ollama; the database wait is patched to fail at once, so run() stops right after.
    """
    monkeypatch.setattr(entry, "wait_for_database", lambda settings: False)

    assert entry.run(make_settings(llm_provider="ollama")) == 1

    messages = [line["message"] for line in log_lines()]
    assert messages.index("model provider") < messages.index("database unreachable")
    provider_line = next(line for line in log_lines() if line["message"] == "model provider")
    assert provider_line["level"] == "INFO"
    assert provider_line["logger"] == "app.startup"
    assert provider_line["provider"] == "ollama"
    assert provider_line["main_model"] == "qwen3.5:4b"
    assert provider_line["small_model"] == "qwen3.5:4b"
    assert provider_line["base_url"] == "http://host.docker.internal:11434"


def test_startup_repairs_interrupted_runs_after_migrations(
    monkeypatch: pytest.MonkeyPatch, log_lines: LogLines
) -> None:
    """run() repairs interrupted answers right after the migrations and before serving (002 FR-024).

    Input: database, migrations and repair patched to succeed (the repair reports 2 rows); uvicorn.run patched.
    """
    calls: list[str] = []
    monkeypatch.setattr(entry, "wait_for_database", lambda settings: True)
    monkeypatch.setattr(entry, "run_migrations", lambda settings: calls.append("migrations"))

    def repair(settings: Settings) -> int:
        calls.append("repair")
        return 2

    monkeypatch.setattr(entry, "repair_interrupted_messages", repair)
    monkeypatch.setattr(entry.uvicorn, "run", lambda *args, **kwargs: calls.append("serve"))

    assert entry.run(make_settings()) == 0

    assert calls == ["migrations", "repair", "serve"]
    repaired = next(line for line in log_lines() if line["message"] == "interrupted runs repaired")
    assert repaired["level"] == "INFO"
    assert repaired["logger"] == "app.startup"
    assert repaired["count"] == 2


def test_a_failing_repair_stops_startup(monkeypatch: pytest.MonkeyPatch, log_lines: LogLines) -> None:
    """If the repair fails, startup logs it and exits 1 without serving, like a failed migration (002 FR-024).

    Input: the repair patched to raise OSError; uvicorn.run would fail the test if called.
    """
    monkeypatch.setattr(entry, "wait_for_database", lambda settings: True)
    monkeypatch.setattr(entry, "run_migrations", lambda settings: None)

    def broken_repair(settings: Settings) -> int:
        raise OSError("database went away")

    monkeypatch.setattr(entry, "repair_interrupted_messages", broken_repair)

    assert entry.run(make_settings()) == 1

    errors = [line for line in log_lines() if line["level"] == "ERROR"]
    assert errors[-1]["message"] == "interrupted runs repair failed"
    assert errors[-1]["logger"] == "app.startup"
    assert "OSError: database went away" in errors[-1]["exception"]
