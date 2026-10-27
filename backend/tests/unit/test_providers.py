"""Building each provider's chat model, and classifying provider errors (FR-001, FR-002, FR-004, FR-015).

Contract: specs/002-model-and-stream/contracts/model-config.md, "What each provider is built with".
Building a model never contacts the provider, so these tests need no network and no real key.
"""

import anthropic
import httpx
import httpx2
import openai
import pytest
from langchain_anthropic import ChatAnthropic
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

from app.llm.config import MODELS_FILE, ModelConfig, load_model_config
from app.llm.fake import FakeChatModel, FakeModelError, FakeRateLimitError, FakeTransientError
from app.llm.providers import MODEL_REQUEST_TIMEOUT_SECONDS, build_chat_model, classify_error
from tests.conftest import make_settings

FAKE_KEY = "sk-test-not-a-real-key"
# openai and the Ollama client use httpx; anthropic 1.x uses httpx2, so each SDK gets its own request object.
REQUEST = httpx.Request("POST", "https://provider.example/v1/chat")
REQUEST2 = httpx2.Request("POST", "https://provider.example/v1/messages")


def config_for(provider: str, monkeypatch: pytest.MonkeyPatch) -> ModelConfig:
    """The repository's models.yaml entry for one provider, with a fake key in the environment."""
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    return load_model_config(make_settings(llm_provider=provider), MODELS_FILE)


def test_ollama_is_built_with_the_entrys_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ollama gets the model, base URL, context window, output limit and thinking off. Input: LLM_PROVIDER=ollama."""
    config = config_for("ollama", monkeypatch)

    model = build_chat_model(config)

    assert isinstance(model, ChatOllama)
    assert model.model == "qwen3.5:4b"
    assert model.base_url == "http://host.docker.internal:11434"
    assert model.num_ctx == config.entry.context_window
    assert model.num_predict == config.entry.output_limit
    assert model.reasoning is False
    assert model.client_kwargs == {"timeout": MODEL_REQUEST_TIMEOUT_SECONDS}


def test_openai_is_built_without_retries_and_with_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """OpenAI gets the key, the output limit, a 60 s timeout and no built-in retries. Input: LLM_PROVIDER=openai."""
    config = config_for("openai", monkeypatch)

    model = build_chat_model(config)

    assert isinstance(model, ChatOpenAI)
    assert model.model_name == config.entry.main
    assert model.max_tokens == config.entry.output_limit
    assert model.request_timeout == MODEL_REQUEST_TIMEOUT_SECONDS
    assert model.max_retries == 0
    assert model.openai_api_key is not None
    assert FAKE_KEY not in repr(model)


def test_anthropic_is_built_without_retries_and_with_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Anthropic gets the key, the output limit, a 60 s timeout and no built-in retries. Input: anthropic."""
    config = config_for("anthropic", monkeypatch)

    model = build_chat_model(config)

    assert isinstance(model, ChatAnthropic)
    assert model.model == config.entry.main
    assert model.max_tokens == config.entry.output_limit
    assert model.default_request_timeout == MODEL_REQUEST_TIMEOUT_SECONDS
    assert model.max_retries == 0
    assert model.anthropic_api_key.get_secret_value() == FAKE_KEY


def test_fake_is_built_with_the_default_script(monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM_PROVIDER=fake builds our scripted model. Input: LLM_PROVIDER=fake."""
    model = build_chat_model(config_for("fake", monkeypatch))

    assert isinstance(model, FakeChatModel)


class StatusError(Exception):
    """An error that carries an HTTP status, the way provider SDK errors do."""

    def __init__(self, status_code: int) -> None:
        super().__init__(f"status {status_code}")
        self.status_code = status_code


def openai_rate_limit() -> Exception:
    return openai.RateLimitError("slow down", response=httpx.Response(429, request=REQUEST), body=None)


def anthropic_rate_limit() -> Exception:
    return anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=REQUEST2), body=None)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (StatusError(429), "rate_limit"),
        (openai_rate_limit(), "rate_limit"),
        (anthropic_rate_limit(), "rate_limit"),
        (FakeRateLimitError("busy"), "rate_limit"),
        (openai.APIConnectionError(request=REQUEST), "transient"),
        (anthropic.APIConnectionError(request=REQUEST2), "transient"),
        (httpx.ConnectError("connection refused", request=REQUEST), "transient"),
        (ConnectionError("reset"), "transient"),
        (TimeoutError(), "transient"),
        (StatusError(500), "transient"),
        (StatusError(502), "transient"),
        (StatusError(503), "transient"),
        (StatusError(504), "transient"),
        (StatusError(529), "transient"),
        (FakeTransientError("blip"), "transient"),
        (StatusError(400), "general"),
        (ValueError("bad input"), "general"),
        (FakeModelError("broken"), "general"),
    ],
    ids=lambda value: type(value).__name__ if isinstance(value, Exception) else str(value),
)
def test_classify_error(error: Exception, expected: str) -> None:
    """Each provider error maps to transient, rate_limit or general (research R7). Input: one error per row."""
    assert classify_error(error) == expected
