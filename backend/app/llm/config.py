"""The model configuration file, backend/config/models.yaml (FR-001 to FR-003).

Contract: specs/002-model-and-stream/contracts/model-config.md. Like an appsettings.json section bound to typed
options: the file is read once, checked against the Pydantic models below, and the entry that LLM_PROVIDER names
is returned with its API key and base URL.
"""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_core import ErrorDetails, PydanticCustomError

from app.core.config import Settings
from app.core.masking import add_secret

MODELS_FILE = Path(__file__).resolve().parents[2] / "config" / "models.yaml"  # /app/config/models.yaml
ERROR_HEADER = "Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):"

# The rule text shown for a bad value of each field. Never the value itself.
FIELD_RULES = {
    "main": "must be non-empty text",
    "small": "must be non-empty text",
    "api_key_env": "must be the name of an environment variable",
    "base_url": "must be an http or https URL",
    "context_window": "must be a whole number greater than 0",
    "output_limit": "must be a whole number greater than 0",
    "price_per_million_input_tokens": "must be a number of 0 or more",
    "price_per_million_output_tokens": "must be a number of 0 or more",
    "reasoning": "must be true or false",
}


class ProviderEntry(BaseModel):
    """One provider's entry under providers: in models.yaml. Unknown keys are refused, so a typo is never ignored."""

    model_config = ConfigDict(extra="forbid")

    main: str = Field(min_length=1)  # the chat model, for example "qwen3.5:4b"
    small: str = Field(min_length=1)  # the side-task model (BE-19, MS4); checked now, built later
    api_key_env: str | None = Field(default=None, min_length=1)  # for example "OPENAI_API_KEY"
    base_url: str | None = None  # for example "http://host.docker.internal:11434"
    context_window: int = Field(gt=0)  # tokens
    output_limit: int = Field(gt=0)  # tokens in one answer
    price_per_million_input_tokens: float = Field(ge=0)  # US dollars
    price_per_million_output_tokens: float = Field(ge=0)  # US dollars
    reasoning: bool  # whether the provider returns reasoning; for Ollama, False also turns thinking off

    @field_validator("base_url")
    @classmethod
    def http_url(cls, value: str | None) -> str | None:
        """Allow only an http or https URL. Input: for example "http://localhost:11434". Output: the same."""
        if value is None:  # no base URL: the provider's default
            return None
        parts = urlsplit(value)  # parts.scheme = "http", parts.hostname = "localhost"
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise PydanticCustomError("url", FIELD_RULES["base_url"])
        return value


class ModelConfigFile(BaseModel):
    """The whole file: one entry per provider name."""

    model_config = ConfigDict(extra="forbid")

    providers: dict[str, ProviderEntry]


# @dataclass(frozen=True) is like a C# record: read-only fields, compared by value.
@dataclass(frozen=True)
class ModelConfig:
    """The selected provider's entry, ready to build a chat model from."""

    provider: str  # "ollama"
    entry: ProviderEntry
    base_url: str | None  # the file's base_url, or OLLAMA_BASE_URL for Ollama when set
    api_key: str | None = field(default=None, repr=False)  # repr=False: never printed, even by accident


class ModelConfigError(Exception):
    """The model configuration is unusable. problems holds one line per problem, naming keys and never values."""

    def __init__(self, problems: list[str]) -> None:
        """Input: for example ["OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)"]."""
        super().__init__("; ".join(problems))
        self.problems = problems


def load_model_config(settings: Settings, path: Path = MODELS_FILE) -> ModelConfig:
    """Read models.yaml, check it, and return the entry for LLM_PROVIDER. Never contacts the provider (FR-003).

    Workflow:
        1. Read the file as YAML. A missing or unreadable file is one problem.
        2. Check every entry against ProviderEntry, so a broken entry is found before anyone switches to it.
        3. Find the entry for settings.llm_provider.
        4. If the entry names an API key variable, read it; it must not be empty.
        5. Register the key with the log masking, so it is masked wherever it appears.
        6. For Ollama, let OLLAMA_BASE_URL override the file's base_url.

    Inputs: the settings (for example llm_provider="ollama") and the file path.
    Output: ModelConfig(provider="ollama", entry=ProviderEntry(main="qwen3.5:4b", ...), base_url="http://...").
    Raises ModelConfigError with lines such as "models.yaml: providers.openai.main: missing".
    """
    raw = _read_yaml(path)
    config_file = _check_file(raw)

    provider = settings.llm_provider  # "ollama"
    entry = config_file.providers.get(provider)
    if entry is None:  # LLM_PROVIDER names a provider the file does not configure
        entries = ", ".join(sorted(config_file.providers))  # "fake, ollama, openai"
        raise ModelConfigError([f"models.yaml: no entry for LLM_PROVIDER={provider} (entries: {entries})"])

    api_key = _read_api_key(entry, provider)
    if api_key is not None:
        add_secret(api_key)  # from now on every log line shows *** instead of the key

    base_url = entry.base_url
    if provider == "ollama" and settings.ollama_base_url is not None:
        base_url = settings.ollama_base_url  # OLLAMA_BASE_URL wins over the file (FR-002)

    return ModelConfig(provider=provider, entry=entry, base_url=base_url, api_key=api_key)


def check_model_config_or_exit(settings: Settings) -> ModelConfig:
    """load_model_config(), or print what is wrong and exit with code 1, like load_settings() (FR-003).

    Input: valid settings. Output: the ModelConfig. On a problem it prints, to stderr,
    "Configuration error. Fix these settings (...):" and then "  OPENAI_API_KEY: missing (...)", and exits 1.
    """
    try:
        return load_model_config(settings)
    except ModelConfigError as error:
        print(ERROR_HEADER, file=sys.stderr)
        for problem in error.problems:  # problem = "OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)"
            print(f"  {problem}", file=sys.stderr)
        raise SystemExit(1) from None  # exit code 1, without a traceback


def _read_yaml(path: Path) -> object:
    """The parsed YAML, or ModelConfigError. Input: for example Path("/app/config/models.yaml")."""
    if not path.exists():
        raise ModelConfigError([f"models.yaml: file not found at {path}"])
    try:
        text = path.read_text(encoding="utf-8")
        return yaml.safe_load(text)  # safe_load builds plain dicts and lists only, never Python objects
    except yaml.YAMLError as error:
        line = getattr(getattr(error, "problem_mark", None), "line", None)  # 0-based line of the problem
        where = f" near line {line + 1}" if isinstance(line, int) else ""
        raise ModelConfigError([f"models.yaml: not valid YAML{where}"]) from None


def _check_file(raw: object) -> ModelConfigFile:
    """Validate the parsed YAML, turning every Pydantic error into one problem line. Input: the dict from the file."""
    try:
        return ModelConfigFile.model_validate(raw)
    except ValidationError as error:
        problems = [_describe(detail) for detail in error.errors()]
        raise ModelConfigError(problems) from None


def _describe(detail: ErrorDetails) -> str:
    """'models.yaml: <where>: <rule>', built from the location and a fixed rule text, never from the value.

    Input: for example {"type": "missing", "loc": ("providers", "openai", "main")}.
    Output: for example "models.yaml: providers.openai.main: missing".
    """
    where = ".".join(str(part) for part in detail["loc"])  # "providers.openai.main"
    if detail["type"] == "missing":
        return f"models.yaml: {where}: missing"
    if detail["type"] == "extra_forbidden":  # a key the models do not define, for example a typo
        return f"models.yaml: {where}: unknown key"
    field_name = str(detail["loc"][-1])  # "output_limit"
    rule = FIELD_RULES.get(field_name, "invalid value")
    return f"models.yaml: {where}: {rule}"


def _read_api_key(entry: ProviderEntry, provider: str) -> str | None:
    """The API key from the variable the entry names, or None if the entry needs no key.

    Inputs: for example (the openai entry, "openai"). Output: the key text. An empty or unset variable raises
    ModelConfigError("OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)").
    """
    if entry.api_key_env is None:  # Ollama and fake need no key
        return None
    key = os.environ.get(entry.api_key_env, "")  # "" when the variable is unset
    if key == "":
        raise ModelConfigError([f"{entry.api_key_env}: missing (needed when LLM_PROVIDER={provider})"])
    return key
