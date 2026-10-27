"""The model configuration file and its startup checks (FR-001 to FR-003, SC-001).

Contract: specs/002-model-and-stream/contracts/model-config.md.
"""

from pathlib import Path

import pytest

from app.core.masking import scrub_text
from app.llm.config import MODELS_FILE, ModelConfigError, load_model_config
from tests.conftest import make_settings

FAKE_KEY = "sk-test-secret-123"

# A small but complete file: one entry per provider, every required field set.
VALID_FILE = """
providers:
  ollama:
    main: qwen3.5:4b
    small: qwen3.5:4b
    base_url: http://host.docker.internal:11434
    context_window: 8192
    output_limit: 2048
    price_per_million_input_tokens: 0
    price_per_million_output_tokens: 0
    reasoning: false
  openai:
    api_key_env: OPENAI_API_KEY
    main: main-model
    small: small-model
    context_window: 100000
    output_limit: 2048
    price_per_million_input_tokens: 1.5
    price_per_million_output_tokens: 6
    reasoning: true
  fake:
    main: fake-scripted
    small: fake-scripted
    context_window: 32000
    output_limit: 2048
    price_per_million_input_tokens: 0
    price_per_million_output_tokens: 0
    reasoning: false
"""


@pytest.fixture(autouse=True)
def no_provider_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test with no API key in the environment."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def write_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "models.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def problems_for(path: Path, **settings_values: object) -> list[str]:
    """The problem lines load_model_config reports for this file and these settings."""
    with pytest.raises(ModelConfigError) as error_info:
        load_model_config(make_settings(**settings_values), path)
    return error_info.value.problems


@pytest.mark.parametrize("provider", ["fake", "ollama", "openai", "anthropic"])
def test_repository_file_is_valid_for_every_provider(monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    """backend/config/models.yaml loads for each provider (SC-001). Input: LLM_PROVIDER=<provider>, keys set."""
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)

    config = load_model_config(make_settings(llm_provider=provider), MODELS_FILE)

    assert config.provider == provider
    assert config.entry.main != ""


def test_repository_file_defaults_to_qwen_on_ollama() -> None:
    """The default entry is Ollama with qwen3.5:4b for both roles (FR-002). Input: LLM_PROVIDER=ollama."""
    config = load_model_config(make_settings(llm_provider="ollama"), MODELS_FILE)

    assert (config.entry.main, config.entry.small) == ("qwen3.5:4b", "qwen3.5:4b")
    assert config.base_url == "http://host.docker.internal:11434"
    assert config.entry.reasoning is False
    assert config.api_key is None


def test_selected_entry_is_returned(tmp_path: Path) -> None:
    """The entry for LLM_PROVIDER comes back with its names and limits. Input: the small file, LLM_PROVIDER=ollama."""
    config = load_model_config(make_settings(llm_provider="ollama"), write_file(tmp_path, VALID_FILE))

    assert config.provider == "ollama"
    assert config.entry.main == "qwen3.5:4b"
    assert config.entry.context_window == 8192
    assert config.entry.output_limit == 2048


def test_ollama_base_url_setting_overrides_the_file(tmp_path: Path) -> None:
    """OLLAMA_BASE_URL wins over the file's base_url (FR-002). Input: ollama_base_url="http://localhost:11434"."""
    path = write_file(tmp_path, VALID_FILE)

    config = load_model_config(make_settings(llm_provider="ollama", ollama_base_url="http://localhost:11434"), path)

    assert config.base_url == "http://localhost:11434"


def test_missing_file_is_reported(tmp_path: Path) -> None:
    """A missing file names its path (FR-003). Input: a path that does not exist."""
    missing = tmp_path / "nowhere" / "models.yaml"

    assert problems_for(missing, llm_provider="fake") == [f"models.yaml: file not found at {missing}"]


def test_unknown_key_is_reported(tmp_path: Path) -> None:
    """A misspelt key is an error, not silently ignored (FR-003). Input: contxt_window instead of context_window."""
    path = write_file(tmp_path, VALID_FILE.replace("    context_window: 8192", "    contxt_window: 8192"))

    problems = problems_for(path, llm_provider="fake")

    assert "models.yaml: providers.ollama.contxt_window: unknown key" in problems
    assert "models.yaml: providers.ollama.context_window: missing" in problems


def test_missing_field_is_reported(tmp_path: Path) -> None:
    """A missing required field names the entry and field (FR-003). Input: openai without main."""
    path = write_file(tmp_path, VALID_FILE.replace("    main: main-model\n", ""))

    assert problems_for(path, llm_provider="fake") == ["models.yaml: providers.openai.main: missing"]


def test_wrong_type_names_the_rule_but_not_the_value(tmp_path: Path) -> None:
    """A bad value gives the rule, never the value. Input: output_limit: lots."""
    path = write_file(tmp_path, VALID_FILE.replace("    output_limit: 2048\n", "    output_limit: lots\n", 1))

    problems = problems_for(path, llm_provider="fake")

    assert problems == ["models.yaml: providers.ollama.output_limit: must be a whole number greater than 0"]


def test_no_entry_for_the_selected_provider(tmp_path: Path) -> None:
    """LLM_PROVIDER with no entry names the provider and the entries there are (FR-003). Input: anthropic."""
    problems = problems_for(write_file(tmp_path, VALID_FILE), llm_provider="anthropic")

    assert problems == ["models.yaml: no entry for LLM_PROVIDER=anthropic (entries: fake, ollama, openai)"]


@pytest.mark.parametrize("value", ["absent", "empty"])
def test_empty_api_key_is_reported_without_any_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """The selected provider's key must be set; the message names the variable only (FR-003).

    Input: LLM_PROVIDER=openai with OPENAI_API_KEY unset or empty.
    """
    if value == "empty":
        monkeypatch.setenv("OPENAI_API_KEY", "")

    problems = problems_for(write_file(tmp_path, VALID_FILE), llm_provider="openai")

    assert problems == ["OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)"]


def test_only_the_selected_providers_key_is_needed(tmp_path: Path) -> None:
    """Ollama needs no key even though the openai entry names one. Input: LLM_PROVIDER=ollama, no keys set."""
    config = load_model_config(make_settings(llm_provider="ollama"), write_file(tmp_path, VALID_FILE))

    assert config.api_key is None


def test_api_key_is_returned_and_masked_in_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A key that was read is masked wherever it appears in a log line (Principle III).

    Input: OPENAI_API_KEY=sk-test-secret-123, then scrub_text on a line that contains it.
    """
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)

    config = load_model_config(make_settings(llm_provider="openai"), write_file(tmp_path, VALID_FILE))

    assert config.api_key == FAKE_KEY
    assert FAKE_KEY not in scrub_text(f"calling the provider with {FAKE_KEY}")
    assert FAKE_KEY not in repr(config)
