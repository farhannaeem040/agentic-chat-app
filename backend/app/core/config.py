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
        """Treat POSTGRES_DB="" (and the other required keys) as not set.

        Input: the raw value, for example "" or "chatapp". Output: the value unchanged, for example "chatapp";
        "" raises the "missing" error, so the message reads "POSTGRES_DB: missing".
        """
        if value == "":  # POSTGRES_DB= with nothing after the equals sign
            raise PydanticCustomError("missing", "Field required")  # reported as "POSTGRES_DB: missing"
        return value  # "chatapp"

    @field_validator("log_level", mode="before")
    @classmethod
    def upper_case_log_level(cls, value: Any) -> Any:
        """Accept the log level in any letter case. Input: for example "debug". Output: "DEBUG"."""
        return value.upper() if isinstance(value, str) else value  # "debug" -> "DEBUG"; a non-string is left as is

    @field_validator("app_origin")
    @classmethod
    def origin_without_path(cls, value: str) -> str:
        """Allow only an http or https origin with no path, query or fragment.

        Input: for example "https://chat.example.com:8443". Output: the same value.
        "http://localhost:8090/app" or "ftp://localhost" raise the "origin" error.
        """
        parts = urlsplit(value)  # parts.scheme = "https", parts.hostname = "chat.example.com", parts.path = ""
        has_extra = parts.path not in ("", "/") or parts.query or parts.fragment  # True for "http://localhost/app"
        if parts.scheme not in ("http", "https") or not parts.hostname or has_extra:  # True for "ftp://localhost"
            raise PydanticCustomError("origin", ORIGIN_RULE)  # "APP_ORIGIN: must be an http or https origin ..."
        return value  # "https://chat.example.com:8443"

    @model_validator(mode="after")
    def no_debug_in_production(self) -> "Settings":
        """Refuse LOG_LEVEL=DEBUG when APP_ENV is production (the default).

        Input: the settings after every field is valid. Output: the same settings;
        log_level="DEBUG" with app_env="production" raises "debug_in_production".
        """
        if self.log_level == "DEBUG" and self.app_env == "production":  # DEBUG would log message text in production
            raise PydanticCustomError("debug_in_production", DEBUG_RULE)  # "LOG_LEVEL: DEBUG is not allowed ..."
        return self

    @property
    def async_database_url(self) -> URL:
        """URL for the running app (async engine).

        Output: for example postgresql+psycopg://chatapp:***@db:5432/chatapp (the password is hidden when printed).
        """
        return self._database_url()  # the same URL as sync_database_url

    @property
    def sync_database_url(self) -> URL:
        """URL for Alembic and tests. psycopg 3 serves both, so the URL is the same.

        Output: for example postgresql+psycopg://chatapp:***@db:5432/chatapp.
        """
        return self._database_url()  # the same URL as async_database_url

    def _database_url(self) -> URL:
        """Build the database URL from the separate POSTGRES_* settings.

        Output: a URL object such as postgresql+psycopg://chatapp:***@db:5432/chatapp, with a password
        like "p@ss%word" escaped correctly.
        """
        # URL.create escapes special characters in the password, unlike string formatting.
        # URL.create("postgresql+psycopg", username="chatapp", password="example-pw", host="db", port=5432, ...)
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    def secret_values(self) -> list[str]:
        """Plain values of every secret setting, so logging can mask them anywhere.

        Output: for example ["example-pw"] when POSTGRES_PASSWORD=example-pw.
        """
        values: list[str] = []
        for name in type(self).model_fields:  # name = "postgres_db", "postgres_user", "postgres_password", ...
            value = getattr(self, name)  # value = SecretStr("**********") for postgres_password
            if isinstance(value, SecretStr):  # only fields declared as SecretStr
                values.append(value.get_secret_value())  # values = ["example-pw"]
        return values


def load_settings() -> Settings:
    """Read settings from the environment, or print what is wrong and exit with code 1.

    Output: the settings, for example Settings(postgres_db="chatapp", app_env="production", ...).
    On a bad value it prints, for example, "  POSTGRES_PORT: must be between 1 and 65535" to stderr and exits 1.
    """
    try:
        return Settings()  # type: ignore[call-arg]  # required values come from the environment
    except ValidationError as error:  # error.errors() = [{"type": "missing", "loc": ("postgres_db",), ...}]
        print("Configuration error. Fix these environment variables (see .env.example):", file=sys.stderr)
        for detail in error.errors():  # detail = {"type": "missing", "loc": ("postgres_db",), ...}
            print(f"  {_describe(detail)}", file=sys.stderr)  # "  POSTGRES_DB: missing"
        raise SystemExit(1) from None  # exit code 1, without the Pydantic traceback (it could hold the value)


def _describe(detail: ErrorDetails) -> str:
    """'KEY: rule', built from the field name and a fixed rule text, never from the input value.

    Input: one Pydantic error, for example {"type": "missing", "loc": ("postgres_db",)}.
    Output: for example "POSTGRES_DB: missing".
    """
    if detail["type"] == "debug_in_production":  # the model-level rule has no field in "loc"
        return f"LOG_LEVEL: {DEBUG_RULE}"  # "LOG_LEVEL: DEBUG is not allowed when APP_ENV is production"
    field = str(detail["loc"][0])  # field = "postgres_db"
    return f"{field.upper()}: {_rule_for(field, detail['type'])}"  # "POSTGRES_DB: missing"


def _rule_for(field: str, error_type: str) -> str:
    """The fixed rule text for one field and error type.

    Inputs: for example ("postgres_port", "int_parsing"). Output: for example "must be between 1 and 65535".
    """
    if error_type == "missing":  # absent or empty
        return "missing"
    if error_type == "origin":  # raised by origin_without_path
        return ORIGIN_RULE  # "must be an http or https origin with no path"
    allowed = get_args(Settings.model_fields[field].annotation)  # the values of a Literal[...], else empty
    if allowed:  # allowed = ("development", "production") for app_env
        return f"must be one of {', '.join(allowed)}"  # "must be one of development, production"
    metadata = Settings.model_fields[field].metadata  # metadata = [Ge(ge=1), Le(le=65535)] for postgres_port
    low = next((item.ge for item in metadata if isinstance(item, Ge)), None)  # low = 1
    high = next((item.le for item in metadata if isinstance(item, Le)), None)  # high = 65535
    if low is not None and high is not None:  # a number field with both limits
        return f"must be between {low} and {high}"  # "must be between 1 and 65535"
    return "invalid value"  # any other field and error; the value itself is never shown
