"""Building the chat model for the selected provider, and recognising provider errors (FR-001, FR-002, FR-004, FR-015).

This is the only module with provider-specific code (FR-004, Principle II): everything else in the app sees
LangChain's BaseChatModel and our own error kinds. Contract: specs/002-model-and-stream/contracts/model-config.md.
Adding a provider means installing its LangChain package, adding a models.yaml entry and adding one `case` to
build_chat_model (SRS FR-AGT-007, owner decision 2026-10-26).
"""

import logging
import os
from typing import Literal

import anthropic
import httpx
import openai
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.core.config import Settings
from app.llm.config import ModelConfig
from app.llm.fake import DEFAULT_SCRIPT, FakeChatModel, FakeModelError, FakeRateLimitError, FakeTransientError

MODEL_REQUEST_TIMEOUT_SECONDS = 60  # every provider call gives up after this long (FR-015)
TRANSIENT_STATUS_CODES = {500, 502, 503, 504, 529}  # server errors and Anthropic's "overloaded" (529)
RATE_LIMIT_STATUS_CODE = 429
TRACING_WARNING = "third-party tracing is on: traces may hold message text. Development only."

ErrorKind = Literal["transient", "rate_limit", "general"]

logger = logging.getLogger("app.startup")


def build_chat_model(config: ModelConfig) -> BaseChatModel:
    """The LangChain chat model for the selected provider's main model. Makes no network call.

    Every provider gets the main model name, the output limit, a 60-second request timeout and no built-in
    retries: stream_answer() retries itself, only before the first text, and counts the retries (research R7).

    Input: for example ModelConfig(provider="ollama", entry=ProviderEntry(main="qwen3.5:4b", ...), ...).
    Output: for example ChatOllama(model="qwen3.5:4b", base_url="http://host.docker.internal:11434", ...).
    """
    entry = config.entry
    # match is like a C# switch statement on the provider name.
    match config.provider:
        case "ollama":
            return ChatOllama(
                model=entry.main,
                base_url=config.base_url,
                num_ctx=entry.context_window,  # Ollama's own default is small; use the whole configured window
                num_predict=entry.output_limit,
                reasoning=entry.reasoning,  # False for qwen3.5:4b: no silent thinking phase before the answer
                client_kwargs={"timeout": MODEL_REQUEST_TIMEOUT_SECONDS},
            )
        case "openai":
            return ChatOpenAI(
                model=entry.main,
                api_key=_secret(config.api_key),
                base_url=config.base_url,
                max_completion_tokens=entry.output_limit,
                timeout=MODEL_REQUEST_TIMEOUT_SECONDS,
                max_retries=0,
            )
        case "anthropic":
            return ChatAnthropic(
                model_name=entry.main,
                api_key=_secret(config.api_key) or SecretStr(""),
                base_url=config.base_url,
                max_tokens_to_sample=entry.output_limit,
                timeout=MODEL_REQUEST_TIMEOUT_SECONDS,
                max_retries=0,
                stop=None,  # no stop sequences; named because ChatAnthropic's typed signature requires it
            )
        case "fake":
            return FakeChatModel(script=DEFAULT_SCRIPT)
        case _:  # cannot happen: Settings allows only the four names above
            raise ValueError(f"no chat model for provider {config.provider}")


def classify_error(error: BaseException) -> ErrorKind:
    """Whether a provider error is worth retrying, is a rate limit, or is anything else (research R7).

    Input: an exception raised while streaming, for example openai.APIConnectionError or FakeTransientError.
    Output: "transient" (retried before the first text), "rate_limit" (reported as rate_limited) or "general".
    """
    # The fake provider's scripted errors behave like the real ones.
    if isinstance(error, FakeRateLimitError):
        return "rate_limit"
    if isinstance(error, FakeTransientError):
        return "transient"
    if isinstance(error, FakeModelError):
        return "general"

    # Rate limits: the SDKs' own types, or any error that carries HTTP status 429.
    if isinstance(error, (openai.RateLimitError, anthropic.RateLimitError)):
        return "rate_limit"
    status_code = getattr(error, "status_code", None)  # set by provider HTTP errors, for example 503
    if status_code == RATE_LIMIT_STATUS_CODE:
        return "rate_limit"

    # Short-lived failures: connection problems, timeouts, and server-side errors.
    connection_errors = (openai.APIConnectionError, anthropic.APIConnectionError, httpx.TransportError)
    if isinstance(error, connection_errors):  # includes the SDKs' timeout errors
        return "transient"
    if isinstance(error, (ConnectionError, TimeoutError)):  # for example the Ollama client when Ollama is not running
        return "transient"
    if status_code in TRANSIENT_STATUS_CODES:
        return "transient"

    return "general"


def apply_tracing_setting(settings: Settings) -> None:
    """Make LangChain's tracing follow LANGSMITH_TRACING, and nothing else (FR-006, research R11).

    LangChain turns tracing on by itself whenever LANGSMITH_TRACING or the older LANGCHAIN_TRACING_V2 says
    "true", so the validated setting is written to both before any model is built. A stray
    LANGCHAIN_TRACING_V2=true can then never switch tracing on behind the setting's back.
    Input: the settings. Output: none; both variables become "true" or "false", with a WARNING when "true".
    """
    value = "true" if settings.langsmith_tracing else "false"
    os.environ["LANGSMITH_TRACING"] = value
    os.environ["LANGCHAIN_TRACING_V2"] = value
    if settings.langsmith_tracing:  # only possible in development (Settings refuses it in production)
        logger.warning(TRACING_WARNING)


def _secret(value: str | None) -> SecretStr | None:
    """The key wrapped so LangChain never prints it.

    Input: for example "sk-proj-abc". Output: SecretStr("**********"), or None when there is no key.
    """
    if value is None:
        return None
    return SecretStr(value)
