"""JSON logging to stdout with the request ID on every line (FR-009).

The line format is defined in specs/001-backend-base/contracts/log-format.md.
"""

import json
import logging
import sys
import time
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.core.config import APP_VERSION, Settings
from app.core.masking import mask_data, register_secrets, scrub_text

LOG_FILE_NAME = "backend.log"
LOG_FILE_MAX_BYTES = 10 * 1024 * 1024
LOG_FILE_BACKUPS = 5
DEBUG_WARNING = "DEBUG logging is on: request and response content is logged. Development only."

# Like AsyncLocal<T>: each request (async task) sees its own value.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# For security events (FR-018). Later features write to it; it can be filtered or routed on its own.
security_logger = logging.getLogger("security")


class JsonFormatter(logging.Formatter):
    def __init__(self, env: str) -> None:
        super().__init__()
        self.env = env

    def format(self, record: logging.LogRecord) -> str:
        """One JSON object per line. Masking happens here, so no line can skip it."""
        line: dict[str, Any] = {
            "ts": _utc_timestamp(record.created),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_text(record.getMessage()),
            "env": self.env,
            "version": APP_VERSION,
            "request_id": request_id_var.get(),
        }
        data = getattr(record, "data", None)
        if isinstance(data, dict):
            masked = mask_data(data)
            if isinstance(masked, dict):  # always true: mask_data keeps the shape it was given
                line.update(masked)
        if record.exc_info:
            line["exception"] = scrub_text(self.formatException(record.exc_info))
        return json.dumps(line, default=str)


def _utc_timestamp(created: float) -> str:
    moment = datetime.fromtimestamp(created, tz=UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def setup_logging(settings: Settings, log_dir: Path = Path("logs")) -> None:
    register_secrets(settings.secret_values())
    formatter = JsonFormatter(settings.app_env)

    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(formatter)
    root.addHandler(stdout_handler)
    root.setLevel(settings.log_level)

    if settings.app_env == "development":
        root.addHandler(_development_file_handler(log_dir, settings.log_retention_days, formatter))

    # SQLAlchemy logs every SQL statement and its parameters at INFO; keep it to problems only.
    logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error", "alembic"):
        library_logger = logging.getLogger(name)
        library_logger.handlers.clear()
        library_logger.propagate = True


def _development_file_handler(log_dir: Path, retention_days: int, formatter: JsonFormatter) -> RotatingFileHandler:
    log_dir.mkdir(parents=True, exist_ok=True)
    _delete_files_older_than(log_dir, retention_days)
    handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME, maxBytes=LOG_FILE_MAX_BYTES, backupCount=LOG_FILE_BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(formatter)
    return handler


def _delete_files_older_than(folder: Path, days: int) -> None:
    cutoff = time.time() - days * 24 * 60 * 60
    for path in folder.iterdir():
        if path.is_file() and path.stat().st_mtime < cutoff:
            path.unlink()


def log_startup_warnings(settings: Settings) -> None:
    if settings.log_level == "DEBUG":
        logging.getLogger("app.startup").warning(DEBUG_WARNING)
