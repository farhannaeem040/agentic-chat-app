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
LOG_FILE_BACKUPS = 4  # backend.log plus 4 rotated files: 5 files in total (FR-010)
DEBUG_WARNING = "DEBUG logging is on: request and response content is logged. Development only."

# Like AsyncLocal<T>: each request (async task) sees its own value.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# For security events (FR-018). Later features write to it; it can be filtered or routed on its own.
security_logger = logging.getLogger("security")


class JsonFormatter(logging.Formatter):
    def __init__(self, env: str) -> None:
        """Remember the environment name for every line. Input: for example "production"."""
        super().__init__()  # the base Formatter with its defaults
        self.env = env  # self.env = "production"

    def format(self, record: logging.LogRecord) -> str:
        """One JSON object per line. Masking happens here, so no line can skip it.

        Input: a log record, for example from logger.info("request", extra={"data": {"route": "/healthz"}}).
        Output: for example '{"ts": "2026-10-24T09:00:00.000Z", "level": "INFO", "logger": "app.request",
        "message": "request", "env": "production", "version": "0.1.0", "request_id": "manual-check-1",
        "route": "/healthz"}'.
        """
        # line = {"ts": "2026-10-24T09:00:00.000Z", "level": "INFO", "logger": "app.request", "message": "request", ...}
        line: dict[str, Any] = {
            "ts": _utc_timestamp(record.created),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_text(record.getMessage()),
            "env": self.env,
            "version": APP_VERSION,
            "request_id": request_id_var.get(),
        }
        data = getattr(record, "data", None)  # data = {"route": "/healthz", "password": "example-pw"}, or None
        if isinstance(data, dict):  # only lines logged with extra={"data": {...}}
            masked = mask_data(data)  # masked = {"route": "/healthz", "password": "***"}
            if isinstance(masked, dict):  # always true: mask_data keeps the shape it was given
                line.update(masked)  # line["route"] = "/healthz", line["password"] = "***"
        if record.exc_info:  # set by logger.exception(...) or exc_info=True
            # line["exception"] = "Traceback (most recent call last): ... RuntimeError: boom password=***"
            line["exception"] = scrub_text(self.formatException(record.exc_info))
        return json.dumps(line, default=str)  # default=str turns values JSON cannot write (a UUID, say) into text


def _utc_timestamp(created: float) -> str:
    """A record's time as UTC with milliseconds. Input: for example 1792832400.123. Output: "...T09:00:00.123Z"."""
    moment = datetime.fromtimestamp(created, tz=UTC)  # moment = datetime(2026, 10, 24, 9, 0, 0, 123000, UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"  # "2026-10-24T09:00:00.123Z"


def setup_logging(settings: Settings, log_dir: Path = Path("logs")) -> None:
    """Send every log line, as masked JSON, to stdout (and in development to a rotating file).

    Inputs: the settings and the folder for the development file, for example Path("logs").
    Output: none. Afterwards logging.getLogger("app.x").info("hi") prints one JSON line at the configured level.
    """
    register_secrets(settings.secret_values())  # the formatter will mask "example-pw" anywhere it appears
    formatter = JsonFormatter(settings.app_env)  # JsonFormatter(env="production")

    root = logging.getLogger()  # the root logger: every named logger passes its lines up to it
    for handler in list(root.handlers):  # handlers left from an earlier setup, if any
        root.removeHandler(handler)  # start clean so no line is written twice

    stdout_handler = logging.StreamHandler(sys.stdout)  # Docker collects stdout
    stdout_handler.setFormatter(formatter)  # every stdout line is masked JSON
    root.addHandler(stdout_handler)
    root.setLevel(settings.log_level)  # "INFO": root.level becomes 20

    if settings.app_env == "development":  # production writes stdout only
        # adds logs/backend.log, rotated at 10 MB, 5 files in total
        root.addHandler(_development_file_handler(log_dir, settings.log_retention_days, formatter))

    # SQLAlchemy logs every SQL statement and its parameters at INFO; keep it to problems only.
    logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error", "alembic"):  # name = "uvicorn"
        library_logger = logging.getLogger(name)
        library_logger.handlers.clear()  # drop the library's own plain-text handlers
        library_logger.propagate = True  # pass its lines up to root, so they become masked JSON too


def _development_file_handler(log_dir: Path, retention_days: int, formatter: JsonFormatter) -> RotatingFileHandler:
    """Create the development log file handler after deleting files older than the retention period.

    Inputs: for example (Path("logs"), 14, formatter). Output: a handler writing logs/backend.log,
    rotated at 10 MB into backend.log.1 to backend.log.4 (5 files in total).
    """
    log_dir.mkdir(parents=True, exist_ok=True)  # creates logs/ if it is missing
    _delete_files_older_than(log_dir, retention_days)  # removes, for example, a 15-day-old backend.log.4
    # RotatingFileHandler("logs/backend.log", maxBytes=10485760, backupCount=4, encoding="utf-8")
    handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME, maxBytes=LOG_FILE_MAX_BYTES, backupCount=LOG_FILE_BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(formatter)  # the file gets the same masked JSON as stdout
    return handler


def _delete_files_older_than(folder: Path, days: int) -> None:
    """Delete files in the folder last changed more than `days` days ago.

    Inputs: for example (Path("logs"), 14). Output: none; a backend.log.4 last written 15 days ago is deleted.
    """
    cutoff = time.time() - days * 24 * 60 * 60  # cutoff = now minus 1209600 seconds for 14 days
    for path in folder.iterdir():  # path = Path("logs/backend.log.4")
        if path.is_file() and path.stat().st_mtime < cutoff:  # a file last changed before the cutoff
            path.unlink()  # deletes logs/backend.log.4


def log_startup_warnings(settings: Settings) -> None:
    """Warn once at startup when DEBUG logging is on (FR-015).

    Input: the settings, for example with log_level="DEBUG". Output: none; logs one WARNING line
    "DEBUG logging is on: request and response content is logged. Development only." Nothing at INFO.
    """
    if settings.log_level == "DEBUG":  # DEBUG logs message text, so it must be visible that it is on
        logging.getLogger("app.startup").warning(DEBUG_WARNING)  # one WARNING line from "app.startup"
