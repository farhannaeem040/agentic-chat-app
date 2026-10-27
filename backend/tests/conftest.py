"""Shared test helpers. Nothing here needs a database."""

import io
import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from app.core.config import Settings
from app.core.logging import JsonFormatter

TEST_PASSWORD = "test-password-123"

# Every field, so values from the container's environment can never leak into a unit test.
# Defaults match the 001 and 002 contracts/configuration.md, except llm_provider: tests always use the
# scripted fake model, so no test needs a key, a network or a real model (Principle II).
BASE_VALUES: dict[str, Any] = {
    "postgres_db": "chatapp",
    "postgres_user": "chatapp",
    "postgres_password": TEST_PASSWORD,
    "postgres_host": "db",
    "postgres_port": 5432,
    "db_startup_wait_seconds": 30,
    "app_env": "production",
    "app_origin": "http://localhost:8090",
    "log_level": "INFO",
    "log_retention_days": 14,
    "llm_provider": "fake",
    "ollama_base_url": None,
    "langsmith_tracing": False,
    "langsmith_api_key": None,
}


def make_settings(**overrides: Any) -> Settings:
    return Settings(**{**BASE_VALUES, **overrides})


LogLines = Callable[[], list[dict[str, Any]]]


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    """For tests that call setup_logging(): put the root logger back afterwards and close new handlers."""
    root = logging.getLogger()
    old_handlers, old_level = list(root.handlers), root.level
    yield
    for handler in root.handlers:
        if handler not in old_handlers:
            handler.close()
    root.handlers = old_handlers
    root.setLevel(old_level)


# A pytest fixture with yield is like an xUnit fixture: code before yield is setup, after it is teardown.
@pytest.fixture
def log_lines() -> Iterator[LogLines]:
    """Capture log lines as parsed JSON. Root level is INFO; a test may lower it to DEBUG."""
    root = logging.getLogger()
    old_level = root.level
    old_handlers = list(root.handlers)

    buffer = io.StringIO()
    handler = logging.StreamHandler(buffer)
    handler.setFormatter(JsonFormatter(env="test"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    def lines() -> list[dict[str, Any]]:
        return [json.loads(text) for text in buffer.getvalue().splitlines() if text]

    yield lines

    root.handlers = old_handlers
    root.setLevel(old_level)


# Async tests (@pytest.mark.anyio) run on asyncio only. Like an `async Task` xUnit test.
@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
