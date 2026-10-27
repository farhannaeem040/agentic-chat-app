"""Configuration from environment variables (001: FR-001, FR-007, FR-011, FR-015; 002: FR-001 to FR-003, FR-006).

Contracts: specs/001-backend-base/contracts/configuration.md and specs/002-model-and-stream/contracts/configuration.md.
"""

import pytest

from app.core.config import Settings, load_settings
from tests.conftest import TEST_PASSWORD

ALL_KEYS = [
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "DB_STARTUP_WAIT_SECONDS",
    "APP_ENV",
    "APP_ORIGIN",
    "LOG_LEVEL",
    "LOG_RETENTION_DAYS",
    "LLM_PROVIDER",
    "OLLAMA_BASE_URL",
    "LANGSMITH_TRACING",
    "LANGSMITH_API_KEY",
]
REQUIRED = {"POSTGRES_DB": "chatapp", "POSTGRES_USER": "chatapp", "POSTGRES_PASSWORD": TEST_PASSWORD}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every config key so the container's .env values never leak in, then set the required ones."""
    for key in ALL_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in REQUIRED.items():
        monkeypatch.setenv(key, value)


def load_and_capture_error(capsys: pytest.CaptureFixture[str]) -> str:
    with pytest.raises(SystemExit) as exit_info:
        load_settings()
    assert exit_info.value.code == 1
    error = capsys.readouterr().err
    assert error.startswith("Configuration error. Fix these environment variables (see .env.example):")
    assert TEST_PASSWORD not in error
    return error


@pytest.mark.parametrize("key", list(REQUIRED))
@pytest.mark.parametrize("missing_as", ["absent", "empty"])
def test_missing_required_key_names_the_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], key: str, missing_as: str
) -> None:
    """A required key that is absent or empty is reported by name. Input: POSTGRES_DB unset, or POSTGRES_DB=""."""
    if missing_as == "absent":
        monkeypatch.delenv(key)
    else:
        monkeypatch.setenv(key, "")

    assert f"  {key}: missing" in load_and_capture_error(capsys)


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("LOG_LEVEL", "LOUD", "LOG_LEVEL: must be one of DEBUG, INFO, WARNING, ERROR"),
        ("APP_ENV", "staging", "APP_ENV: must be one of development, production"),
        ("POSTGRES_PORT", "0", "POSTGRES_PORT: must be between 1 and 65535"),
        ("POSTGRES_PORT", "not-a-number", "POSTGRES_PORT: must be between 1 and 65535"),
        ("DB_STARTUP_WAIT_SECONDS", "601", "DB_STARTUP_WAIT_SECONDS: must be between 0 and 600"),
        ("LOG_RETENTION_DAYS", "0", "LOG_RETENTION_DAYS: must be between 1 and 365"),
        ("APP_ORIGIN", "http://localhost:8090/app", "APP_ORIGIN: must be an http or https origin with no path"),
        ("APP_ORIGIN", "ftp://localhost", "APP_ORIGIN: must be an http or https origin with no path"),
    ],
)
def test_invalid_value_names_the_key_and_rule_but_not_the_value(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], key: str, value: str, expected: str
) -> None:
    """A bad value prints the key and rule, never the value. Input: for example LOG_LEVEL=LOUD, POSTGRES_PORT=0."""
    monkeypatch.setenv(key, value)

    error = load_and_capture_error(capsys)

    assert expected in error
    assert value not in error.replace(expected, "")


def test_debug_is_refused_in_production(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """DEBUG logging is refused in production. Input: LOG_LEVEL=DEBUG, APP_ENV=production."""
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("APP_ENV", "production")

    assert "LOG_LEVEL: DEBUG is not allowed when APP_ENV is production" in load_and_capture_error(capsys)


def test_debug_is_refused_when_app_env_is_absent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """DEBUG is refused when APP_ENV is unset, since it defaults to production. Input: LOG_LEVEL=DEBUG only."""
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    assert "LOG_LEVEL: DEBUG is not allowed when APP_ENV is production" in load_and_capture_error(capsys)


def test_lower_case_log_level_is_accepted_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    """A lower-case level is accepted and upper-cased. Input: LOG_LEVEL=debug, APP_ENV=development."""
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("APP_ENV", "development")

    assert load_settings().log_level == "DEBUG"


def test_defaults_match_the_contract() -> None:
    """Optional keys default to the contract values. Input: only POSTGRES_DB, _USER and _PASSWORD are set."""
    settings = load_settings()

    assert settings.postgres_host == "db"
    assert settings.postgres_port == 5432
    assert settings.db_startup_wait_seconds == 30
    assert settings.app_env == "production"
    assert settings.app_origin == "http://localhost:8090"
    assert settings.log_level == "INFO"
    assert settings.log_retention_days == 14


def test_https_origin_with_port_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """An https origin with a port is a valid APP_ORIGIN. Input: APP_ORIGIN=https://chat.example.com:8443."""
    monkeypatch.setenv("APP_ORIGIN", "https://chat.example.com:8443")

    assert load_settings().app_origin == "https://chat.example.com:8443"


def test_secret_values_lists_the_password() -> None:
    """secret_values() returns the password and repr() hides it. Input: POSTGRES_PASSWORD=test-password-123."""
    settings: Settings = load_settings()

    assert settings.secret_values() == [TEST_PASSWORD]
    assert TEST_PASSWORD not in repr(settings)


def test_llm_provider_defaults_to_ollama() -> None:
    """With no LLM_PROVIDER the backend uses Ollama (FR-001). Input: LLM_PROVIDER unset."""
    assert load_settings().llm_provider == "ollama"


@pytest.mark.parametrize(("value", "expected"), [("FAKE", "fake"), ("Ollama", "ollama"), ("openai", "openai")])
def test_llm_provider_is_accepted_in_any_letter_case(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: str
) -> None:
    """LLM_PROVIDER is case-insensitive and stored lower-case. Input: for example LLM_PROVIDER=FAKE."""
    monkeypatch.setenv("LLM_PROVIDER", value)

    assert load_settings().llm_provider == expected


def test_unknown_llm_provider_lists_the_allowed_values(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unknown provider names the key and the four allowed values (FR-003). Input: LLM_PROVIDER=gemini."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    error = load_and_capture_error(capsys)

    assert "  LLM_PROVIDER: must be one of fake, ollama, openai, anthropic" in error
    assert "gemini" not in error


def test_tracing_is_refused_in_production(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Tracing may only be on in development (FR-006). Input: LANGSMITH_TRACING=true, APP_ENV=production."""
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2-example-key")
    monkeypatch.setenv("APP_ENV", "production")

    error = load_and_capture_error(capsys)

    assert "  LANGSMITH_TRACING: tracing is not allowed when APP_ENV is production" in error
    assert "lsv2-example-key" not in error


def test_tracing_needs_its_api_key(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Tracing on without a key is refused (FR-006). Input: LANGSMITH_TRACING=true, LANGSMITH_API_KEY empty."""
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "")
    monkeypatch.setenv("APP_ENV", "development")

    assert "  LANGSMITH_API_KEY: missing (needed when LANGSMITH_TRACING=true)" in load_and_capture_error(capsys)


def test_tracing_is_allowed_in_development_and_its_key_is_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """In development tracing can be on, and the key is masked like the password. Input: tracing on with a key."""
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2-example-key")
    monkeypatch.setenv("APP_ENV", "development")

    settings = load_settings()

    assert settings.langsmith_tracing is True
    assert "lsv2-example-key" in settings.secret_values()
    assert "lsv2-example-key" not in repr(settings)


def test_tracing_is_off_by_default() -> None:
    """Tracing is off unless switched on (FR-006). Input: LANGSMITH_TRACING unset."""
    settings = load_settings()

    assert settings.langsmith_tracing is False
    assert settings.langsmith_api_key is None


def test_empty_ollama_base_url_means_use_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """OLLAMA_BASE_URL= (empty) counts as not set, so models.yaml decides (FR-002). Input: OLLAMA_BASE_URL=""."""
    monkeypatch.setenv("OLLAMA_BASE_URL", "")

    assert load_settings().ollama_base_url is None


def test_ollama_base_url_is_kept_as_given(monkeypatch: pytest.MonkeyPatch) -> None:
    """An http URL is accepted unchanged (FR-002). Input: OLLAMA_BASE_URL=http://localhost:11434."""
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")

    assert load_settings().ollama_base_url == "http://localhost:11434"


def test_ollama_base_url_must_be_http(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A non-http OLLAMA_BASE_URL is refused (FR-002). Input: OLLAMA_BASE_URL=ftp://localhost."""
    monkeypatch.setenv("OLLAMA_BASE_URL", "ftp://localhost")

    assert "  OLLAMA_BASE_URL: must be an http or https URL" in load_and_capture_error(capsys)
