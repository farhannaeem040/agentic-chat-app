"""Streaming one answer from the chat model, with retries before the first text (FR-010, FR-015).

Rules: specs/002-model-and-stream/research.md R7. Provider exceptions never leave this package: callers see
text fragments, or a ModelCallError with a category from the fixed list in contracts/stream-events.md.
"""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from app.llm.providers import classify_error

RETRY_DELAYS_SECONDS: tuple[float, ...] = (0.5, 1.0)  # one delay per retry: at most 2 retries (FR-015)

ModelErrorCategory = Literal["model_error", "rate_limited"]

logger = logging.getLogger("app.run")


class ModelCallError(Exception):
    """The model could not give an answer. category is "model_error" or "rate_limited"; the cause is chained."""

    def __init__(self, category: ModelErrorCategory) -> None:
        """Input: for example "rate_limited"."""
        super().__init__(category)
        self.category: ModelErrorCategory = category


@dataclass
class ModelCallStats:
    """What one model call did, for the "model call" log line (FR-026)."""

    retries: int = 0  # how many times the call was retried, 0 to 2
    first_text_ms: float | None = None  # time from the first attempt to the first text; None if no text came
    chunks: int = 0  # how many non-empty fragments were yielded


# An async generator: like a C# method returning IAsyncEnumerable<string> with `yield return`,
# consumed with `async for` (C#: `await foreach`). AsyncGenerator[str, None] yields str and receives nothing.
async def stream_answer(
    chat_model: BaseChatModel,
    model_input: list[BaseMessage],
    stats: ModelCallStats,
    log_fields: dict[str, str],
) -> AsyncGenerator[str, None]:
    """Yield the answer's text fragments as the model produces them.

    Workflow:
        1. Call the model with streaming and yield each chunk's text that is not empty. LangChain's .text is the
           same for every provider (Anthropic sends content blocks, OpenAI and Ollama send strings).
        2. If the call fails before any text was yielded and the error is transient, wait the next delay in
           RETRY_DELAYS_SECONDS, log "model call retry", and call again; at most two retries.
        3. Once any text has been yielded there is no retry, so the answer is never repeated.
        4. Any failure that is not retried leaves as ModelCallError: "rate_limited" for a rate limit, otherwise
           "model_error" (also when the retries ran out, for example when Ollama is not running).
        5. Cancellation (stop, disconnect, the run limit) is not caught: it passes through unchanged.

    Inputs: the chat model, the model input, a ModelCallStats to fill in, and IDs for the log lines, for example
    {"run_id": "c1d2...", "thread_id": "a1b2..."}. Output: fragments such as "The capital ", "of France is Paris."
    """
    started = time.perf_counter()
    total_attempts = len(RETRY_DELAYS_SECONDS) + 1  # 3: the first call and two retries
    for attempt in range(total_attempts):  # attempt = 0, 1, 2
        text_was_sent = False
        try:
            async for chunk in chat_model.astream(model_input):
                text = chunk.text  # "" for chunks that carry only metadata
                if text == "":
                    continue
                if stats.first_text_ms is None:
                    stats.first_text_ms = round((time.perf_counter() - started) * 1000, 1)
                text_was_sent = True
                stats.chunks += 1
                yield text
            return  # the model finished its answer
        except Exception as error:  # CancelledError is not an Exception subclass, so it is never caught here
            kind = classify_error(error)  # "transient", "rate_limit" or "general"
            retries_left = attempt < total_attempts - 1
            if kind != "transient" or text_was_sent or not retries_left:
                raise ModelCallError(_category_for(kind)) from error
            delay = RETRY_DELAYS_SECONDS[attempt]  # 0.5 s before the first retry, 1.0 s before the second
            details = {**log_fields, "attempt": attempt + 1, "error_type": type(error).__name__, "delay_seconds": delay}
            logger.warning("model call retry", extra={"data": details})  # the class name only, never the message
            stats.retries += 1
            await asyncio.sleep(delay)


def _category_for(kind: str) -> ModelErrorCategory:
    """The error event category for an error kind. Input: "rate_limit". Output: "rate_limited"."""
    if kind == "rate_limit":
        return "rate_limited"
    return "model_error"
