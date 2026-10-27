"""The scripted fake chat model: no network, no key, no cost (FR-005).

Contract: specs/002-model-and-stream/contracts/model-config.md, "Fake provider script". Tests choose a script to
make the model slow, fail at a chosen chunk, or fail a few times before it answers, so stop, timeout, retry and
errors can all be tested through exactly the same astream() path a real provider uses.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field

FailureKind = Literal["transient", "rate_limit", "general"]

DEFAULT_REPLY = (
    "This is the fake model. It streams a fixed answer one word at a time so you can watch the stream "
    "and try stop without a real model. Nothing here comes from a language model, no network is used, "
    "and no key is needed. Set LLM_PROVIDER to ollama, openai or anthropic in the .env file to talk to a "
    "real model instead. This sentence is only here to make the answer long enough to stop."
)


class FakeTransientError(Exception):
    """A short-lived failure, like a dropped connection or a busy provider. Retried before the first text."""


class FakeRateLimitError(Exception):
    """The provider's rate limit. Never retried; reported with the rate-limit category."""


class FakeModelError(Exception):
    """Any other model failure. Never retried; reported as a model error."""


def _default_chunks() -> list[str]:
    """DEFAULT_REPLY split into words, each followed by a space except the last: ["This ", "is ", ..., "stop."]."""
    words = DEFAULT_REPLY.split(" ")
    chunks: list[str] = []
    for index, word in enumerate(words):
        is_last = index == len(words) - 1
        if is_last:
            chunks.append(word)
        else:
            chunks.append(word + " ")
    return chunks


@dataclass
class FakeScript:
    """What the fake model streams and how it fails. Every field has a default, so FakeScript() is the default reply.

    Example: FakeScript(chunks=["Hel", "lo"], delay_seconds=0.05, fail_at_chunk=1, failure="transient")
    streams "Hel", then raises FakeTransientError instead of streaming "lo".
    """

    chunks: list[str] = field(default_factory=_default_chunks)
    delay_seconds: float = 0.0  # waited before each chunk
    fail_at_chunk: int | None = None  # raise just before this chunk index; 0 fails before any text
    failure: FailureKind = "general"
    failing_calls: int | None = None  # only the first N calls fail; None means every call fails


DEFAULT_SCRIPT = FakeScript(delay_seconds=0.1)  # about 6 seconds in total: long enough to try stop by hand


# Subclassing LangChain's abstract chat model and overriding its protected hooks, like overriding
# protected methods of an abstract base class in C#.
class FakeChatModel(BaseChatModel):
    """A LangChain chat model that streams a FakeScript. Built for LLM_PROVIDER=fake and used by every test."""

    script: FakeScript = Field(default_factory=lambda: DEFAULT_SCRIPT)
    calls_made: int = 0  # how many times the model was called
    received_inputs: list[list[BaseMessage]] = Field(default_factory=list)  # the messages of each call

    @property
    def _llm_type(self) -> str:
        """The name LangChain uses for this model type in traces."""
        return "fake-scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        """The whole reply at once (the non-streaming path). Input: the messages. Output: the chunks joined."""
        self.received_inputs.append(messages)
        self.calls_made += 1
        reply = AIMessage(content="".join(self.script.chunks))
        return ChatResult(generations=[ChatGeneration(message=reply)])

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        """Stream the script chunk by chunk, failing where the script says (FR-005).

        Workflow:
            1. Record the input and count the call.
            2. For each chunk: wait delay_seconds, raise the scripted failure if this is the failing chunk and
               this call is one that fails, otherwise yield the chunk.
            3. If fail_at_chunk is at or past the end, fail after the last chunk.
            4. End with one empty chunk, as real providers do.

        Input: the model input, for example [SystemMessage(...), HumanMessage("Hi")].
        Output: chunks such as ChatGenerationChunk(message=AIMessageChunk(content="This ")).
        """
        self.received_inputs.append(messages)
        self.calls_made += 1
        this_call_fails = self._this_call_fails()

        for index, text in enumerate(self.script.chunks):  # index = 0, text = "This "
            if self.script.delay_seconds > 0:
                await asyncio.sleep(self.script.delay_seconds)
            if this_call_fails and index == self.script.fail_at_chunk:
                raise self._scripted_error()
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=text))
            if run_manager is not None:  # lets LangChain callbacks (for example tracing) see each token
                await run_manager.on_llm_new_token(text, chunk=chunk)
            yield chunk

        fails_after_the_end = self.script.fail_at_chunk is not None and self.script.fail_at_chunk >= len(
            self.script.chunks
        )
        if this_call_fails and fails_after_the_end:
            raise self._scripted_error()

        # Real providers end with a chunk that has no text (it carries metadata), and LangChain needs at least
        # one chunk; so an empty script still answers, with an empty answer (spec edge case).
        yield ChatGenerationChunk(message=AIMessageChunk(content=""))

    def _this_call_fails(self) -> bool:
        """Whether the current call is one that the script makes fail. calls_made is already counted."""
        if self.script.fail_at_chunk is None:  # the script never fails
            return False
        if self.script.failing_calls is None:  # every call fails
            return True
        return self.calls_made <= self.script.failing_calls  # only the first N calls fail

    def _scripted_error(self) -> Exception:
        """The exception for the script's failure kind, for example FakeTransientError("scripted transient failure")."""
        match self.script.failure:
            case "transient":
                return FakeTransientError("scripted transient failure")
            case "rate_limit":
                return FakeRateLimitError("scripted rate limit")
            case "general":
                return FakeModelError("scripted model failure")
