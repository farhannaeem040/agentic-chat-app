"""stream_answer(): retries before the first text, error categories, call statistics (FR-010, FR-015).

Rules: specs/002-model-and-stream/research.md R7.
"""

import asyncio

import pytest
from langchain_core.messages import BaseMessage, HumanMessage

from app.llm import streaming
from app.llm.fake import FakeChatModel, FakeScript
from app.llm.streaming import ModelCallError, ModelCallStats, stream_answer
from tests.conftest import LogLines

pytestmark = pytest.mark.anyio

QUESTION: list[BaseMessage] = [HumanMessage("Hello?")]
LOG_FIELDS = {"run_id": "run-1", "thread_id": "thread-1"}


@pytest.fixture(autouse=True)
def no_retry_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retries wait 0 seconds in tests, so the suite stays fast (SC-009)."""
    monkeypatch.setattr(streaming, "RETRY_DELAYS_SECONDS", (0.0, 0.0))


async def collect(model: FakeChatModel) -> tuple[list[str], ModelCallStats]:
    """Every fragment stream_answer yields, and the statistics it collected."""
    stats = ModelCallStats()
    fragments: list[str] = []
    async for fragment in stream_answer(model, QUESTION, stats, LOG_FIELDS):
        fragments.append(fragment)
    return fragments, stats


async def test_a_normal_answer_streams_every_fragment() -> None:
    """Every non-empty chunk comes through in order, with no retries. Input: chunks "Hel", "lo"."""
    fragments, stats = await collect(FakeChatModel(script=FakeScript(chunks=["Hel", "lo"])))

    assert fragments == ["Hel", "lo"]
    assert stats.retries == 0
    assert stats.first_text_ms is not None
    assert stats.chunks == 2


async def test_two_transient_failures_are_retried_then_the_answer_streams(log_lines: LogLines) -> None:
    """A transient failure before any text is retried, at most twice (FR-015).

    Input: a script whose first two calls fail at chunk 0 with a transient error.
    """
    script = FakeScript(chunks=["ok"], fail_at_chunk=0, failure="transient", failing_calls=2)
    model = FakeChatModel(script=script)

    fragments, stats = await collect(model)

    assert fragments == ["ok"]
    assert stats.retries == 2
    assert model.calls_made == 3
    retry_lines = [line for line in log_lines() if line["message"] == "model call retry"]
    assert [line["attempt"] for line in retry_lines] == [1, 2]
    assert all(line["level"] == "WARNING" for line in retry_lines)
    assert all(line["error_type"] == "FakeTransientError" for line in retry_lines)
    assert all(line["run_id"] == "run-1" for line in retry_lines)


async def test_a_third_transient_failure_becomes_a_model_error() -> None:
    """After two retries the call gives up with the model error category (provider unreachable).

    Input: a script whose every call fails at chunk 0 with a transient error.
    """
    model = FakeChatModel(script=FakeScript(chunks=["ok"], fail_at_chunk=0, failure="transient"))

    with pytest.raises(ModelCallError) as error_info:
        await collect(model)

    assert error_info.value.category == "model_error"
    assert model.calls_made == 3


async def test_a_rate_limit_is_not_retried() -> None:
    """A rate limit is reported at once with its own category (spec edge case). Input: rate_limit at chunk 0."""
    model = FakeChatModel(script=FakeScript(chunks=["ok"], fail_at_chunk=0, failure="rate_limit"))

    with pytest.raises(ModelCallError) as error_info:
        await collect(model)

    assert error_info.value.category == "rate_limited"
    assert model.calls_made == 1


async def test_no_retry_once_text_has_been_streamed() -> None:
    """After the first text there is no retry, so the answer is never repeated (FR-015).

    Input: a transient failure at chunk 2 of "a", "b", "c".
    """
    model = FakeChatModel(script=FakeScript(chunks=["a", "b", "c"], fail_at_chunk=2, failure="transient"))
    stats = ModelCallStats()
    fragments: list[str] = []

    with pytest.raises(ModelCallError) as error_info:
        async for fragment in stream_answer(model, QUESTION, stats, LOG_FIELDS):
            fragments.append(fragment)

    assert fragments == ["a", "b"]
    assert error_info.value.category == "model_error"
    assert model.calls_made == 1
    assert stats.retries == 0


async def test_a_general_failure_is_not_retried() -> None:
    """Any other model failure is a model error at once. Input: a general failure at chunk 0."""
    model = FakeChatModel(script=FakeScript(chunks=["ok"], fail_at_chunk=0, failure="general"))

    with pytest.raises(ModelCallError) as error_info:
        await collect(model)

    assert error_info.value.category == "model_error"
    assert model.calls_made == 1


async def test_cancellation_passes_through_unchanged() -> None:
    """Cancelling the caller is not a model error: CancelledError comes out as it is (stop, disconnect).

    Input: a slow script, cancelled while it waits for its second chunk.
    """
    model = FakeChatModel(script=FakeScript(chunks=["a", "b"], delay_seconds=0.5))
    task = asyncio.create_task(collect(model))
    await asyncio.sleep(0.1)

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
