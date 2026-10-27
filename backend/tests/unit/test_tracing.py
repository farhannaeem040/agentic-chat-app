"""The third-party tracing guard (FR-006). Contract: specs/002-model-and-stream/contracts/configuration.md."""

import os

import pytest

from app.llm.providers import apply_tracing_setting
from tests.conftest import LogLines, make_settings


@pytest.fixture(autouse=True)
def restore_tracing_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """monkeypatch puts both variables back after each test, whatever apply_tracing_setting wrote."""
    monkeypatch.setenv("LANGSMITH_TRACING", "placeholder")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "placeholder")


def test_tracing_is_switched_off_by_default(monkeypatch: pytest.MonkeyPatch, log_lines: LogLines) -> None:
    """With the default setting both LangChain variables say false, even a stray old one.

    Input: LANGCHAIN_TRACING_V2=true in the environment, LANGSMITH_TRACING not enabled in the settings.
    """
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")

    apply_tracing_setting(make_settings())

    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert not [line for line in log_lines() if line["level"] == "WARNING"]


def test_tracing_on_in_development_sets_both_and_warns(log_lines: LogLines) -> None:
    """Tracing on in development sets both variables and logs one WARNING (FR-006).

    Input: settings with app_env="development", langsmith_tracing=True and a key.
    """
    settings = make_settings(app_env="development", langsmith_tracing=True, langsmith_api_key="lsv2-example-key")

    apply_tracing_setting(settings)

    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGCHAIN_TRACING_V2"] == "true"
    warnings = [line for line in log_lines() if line["level"] == "WARNING"]
    assert [line["message"] for line in warnings] == [
        "third-party tracing is on: traces may hold message text. Development only."
    ]
