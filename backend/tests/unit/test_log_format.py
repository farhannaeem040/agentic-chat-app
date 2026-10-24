"""JSON log line format and masking in the formatter (FR-009, FR-016, FR-018)."""

import logging
from pathlib import Path

import pytest

from app.core.logging import setup_logging
from tests.conftest import LogLines, make_settings

REQUIRED_FIELDS = {"ts", "level", "logger", "message", "env", "version", "request_id"}


def test_every_line_has_the_required_fields(log_lines: LogLines) -> None:
    """Every line has ts, level, logger, message, env, version, request_id. Input: info("something happened")."""
    logging.getLogger("app.test").info("something happened")

    line = log_lines()[-1]
    assert line.keys() >= REQUIRED_FIELDS
    assert line["level"] == "INFO"
    assert line["logger"] == "app.test"
    assert line["message"] == "something happened"
    assert line["request_id"] is None
    assert line["ts"].endswith("Z")


def test_extra_data_is_merged_at_top_level_and_masked(log_lines: LogLines) -> None:
    """extra data joins the line's top level, masked. Input: extra={"data": {"route": "/x", "password": "hunter2"}}."""
    logging.getLogger("app.test").info("event", extra={"data": {"route": "/x", "password": "hunter2"}})

    line = log_lines()[-1]
    assert line["route"] == "/x"
    assert line["password"] == "***"


def test_secret_in_message_is_masked(log_lines: LogLines) -> None:
    """A secret in the message text is masked. Input: warning("retrying with password=hunter2")."""
    logging.getLogger("app.test").warning("retrying with password=hunter2")

    assert "hunter2" not in log_lines()[-1]["message"]


def test_exception_has_traceback_and_is_masked(log_lines: LogLines) -> None:
    """An exception adds a masked traceback. Input: logger.exception after ValueError("bad password=hunter2")."""
    try:
        raise ValueError("bad password=hunter2")
    except ValueError:
        logging.getLogger("app.test").exception("failed")

    line = log_lines()[-1]
    assert "Traceback" in line["exception"]
    assert "ValueError" in line["exception"]
    assert "hunter2" not in line["exception"]


def test_security_logger_lines_are_tagged(log_lines: LogLines) -> None:
    """Lines from the security logger carry logger "security". Input: getLogger("security").info("login failed")."""
    logging.getLogger("security").info("login failed")

    assert log_lines()[-1]["logger"] == "security"


@pytest.mark.usefixtures("restore_root_logger")
def test_sql_statements_are_not_logged_even_at_debug(tmp_path: Path) -> None:
    """SQLAlchemy stays at WARNING when the app logs DEBUG. Input: setup_logging with LOG_LEVEL=DEBUG in development."""
    setup_logging(make_settings(app_env="development", log_level="DEBUG"), log_dir=tmp_path)

    assert logging.getLogger().isEnabledFor(logging.DEBUG)
    assert not logging.getLogger("sqlalchemy.engine").isEnabledFor(logging.INFO)
