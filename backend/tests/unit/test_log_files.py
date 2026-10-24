"""Development log file with rotation and retention, and the DEBUG startup warning (FR-010, FR-015)."""

import logging
import os
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

from app.core.logging import log_startup_warnings, setup_logging
from tests.conftest import LogLines, make_settings

DAY_SECONDS = 24 * 60 * 60

pytestmark = pytest.mark.usefixtures("restore_root_logger")


def file_handlers() -> list[RotatingFileHandler]:
    return [handler for handler in logging.getLogger().handlers if isinstance(handler, RotatingFileHandler)]


def test_development_writes_a_rotating_file(tmp_path: Path) -> None:
    setup_logging(make_settings(app_env="development"), log_dir=tmp_path)

    [handler] = file_handlers()
    assert Path(handler.baseFilename) == tmp_path / "backend.log"
    assert handler.maxBytes == 10 * 1024 * 1024
    assert handler.backupCount == 5


def test_old_log_files_are_deleted_at_setup(tmp_path: Path) -> None:
    old_file = tmp_path / "backend.log.5"
    new_file = tmp_path / "backend.log.1"
    old_file.write_text("old")
    new_file.write_text("new")
    fifteen_days_ago = time.time() - 15 * DAY_SECONDS
    os.utime(old_file, (fifteen_days_ago, fifteen_days_ago))

    setup_logging(make_settings(app_env="development", log_retention_days=14), log_dir=tmp_path)

    assert not old_file.exists()
    assert new_file.exists()


def test_production_writes_no_file(tmp_path: Path) -> None:
    setup_logging(make_settings(app_env="production"), log_dir=tmp_path)

    assert file_handlers() == []
    assert list(tmp_path.iterdir()) == []


def test_debug_startup_warning(log_lines: LogLines) -> None:
    log_startup_warnings(make_settings(app_env="development", log_level="DEBUG"))

    warnings = [line for line in log_lines() if line["level"] == "WARNING"]
    assert len(warnings) == 1
    assert warnings[0]["logger"] == "app.startup"
    assert warnings[0]["message"] == "DEBUG logging is on: request and response content is logged. Development only."


def test_no_warning_at_info(log_lines: LogLines) -> None:
    log_startup_warnings(make_settings(app_env="development", log_level="INFO"))

    assert [line for line in log_lines() if line["level"] == "WARNING"] == []
