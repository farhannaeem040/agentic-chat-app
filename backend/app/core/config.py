"""Application settings, read from environment variables only (FR-001).

The keys, defaults and rules are defined in specs/001-backend-base/contracts/configuration.md.
"""

import sys
from typing import Any, Literal, get_args
from urllib.parse import urlsplit

from annotated_types import Ge, Le
from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_core import ErrorDetails, PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

APP_VERSION = "0.1.0"

ORIGIN_RULE = "must be an http or https origin with no path"
DEBUG_RULE = "DEBUG is not allowed when APP_ENV is production"


# Like IOptions<T> bound from configuration, with DataAnnotations-style validation.
class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")

    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr  # prints as ********** so it never leaks by accident
    postgres_host: str = "db"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    db_startup_wait_seconds: int = Field(default=30, ge=0, le=600)
    # Literal[...] is like an enum restricted to these string values.
    app_env: Literal["development", "production"] = "production"
    app_origin: str = "http://localhost:8090"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_retention_days: int = Field(default=14, ge=1, le=365)

    # A validator is like a custom DataAnnotations attribute; "before" runs on the raw input.
    @field_validator("postgres_db", "postgres_user", "postgres_password", mode="before")
    @classmethod
    def empty_counts_as_missing(cls, value: Any) -> Any:
        if value == "":
            raise PydanticCustomError("missing", "Field required")
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def upper_case_log_level(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value

    @field_validator("app_origin")
    @classmethod
    def origin_without_path(cls, value: str) -> str:
        parts = urlsplit(value)
        has_extra = parts.path not in ("", "/") or parts.query or parts.fragment
        if parts.scheme not in ("http", "https") or not parts.hostname or has_extra:
            raise PydanticCustomError("origin", ORIGIN_RULE)
        return value

    @model_validator(mode="after")
    def no_debug_in_production(self) -> "Settings":
        if self.log_level == "DEBUG" and self.app_env == "production":
            raise PydanticCustomError("debug_in_production", DEBUG_RULE)
        return self

    @property
    def async_database_url(self) -> URL:
        """URL for the running app (async engine)."""
        return self._database_url()

    @property
    def sync_database_url(self) -> URL:
        """URL for Alembic and tests. psycopg 3 serves both, so the URL is the same."""
        return self._database_url()

    def _database_url(self) -> URL:
        # URL.create escapes special characters in the password, unlike string formatting.
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    def secret_values(self) -> list[str]:
        """Plain values of every secret setting, so logging can mask them anywhere."""
        values: list[str] = []
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, SecretStr):
                values.append(value.get_secret_value())
        return values


def load_settings() -> Settings:
    """Read settings from the environment, or print what is wrong and exit with code 1."""
    try:
        return Settings()  # type: ignore[call-arg]  # required values come from the environment
    except ValidationError as error:
        print("Configuration error. Fix these environment variables (see .env.example):", file=sys.stderr)
        for detail in error.errors():
            print(f"  {_describe(detail)}", file=sys.stderr)
        raise SystemExit(1) from None


def _describe(detail: ErrorDetails) -> str:
    """'KEY: rule', built from the field name and a fixed rule text, never from the input value."""
    if detail["type"] == "debug_in_production":
        return f"LOG_LEVEL: {DEBUG_RULE}"
    field = str(detail["loc"][0])
    return f"{field.upper()}: {_rule_for(field, detail['type'])}"


def _rule_for(field: str, error_type: str) -> str:
    if error_type == "missing":
        return "missing"
    if error_type == "origin":
        return ORIGIN_RULE
    allowed = get_args(Settings.model_fields[field].annotation)  # the values of a Literal[...], else empty
    if allowed:
        return f"must be one of {', '.join(allowed)}"
    metadata = Settings.model_fields[field].metadata
    low = next((item.ge for item in metadata if isinstance(item, Ge)), None)
    high = next((item.le for item in metadata if isinstance(item, Le)), None)
    if low is not None and high is not None:
        return f"must be between {low} and {high}"
    return "invalid value"
