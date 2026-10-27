"""The scripted fake chat model (FR-005). Contract: specs/002-model-and-stream/contracts/model-config.md."""

import socket
import time

import pytest
from langchain_core.messages import BaseMessage, HumanMessage

from app.llm.fake import (
    DEFAULT_SCRIPT,
    FailureKind,
    FakeChatModel,
    FakeModelError,
    FakeRateLimitError,
    FakeScript,
    FakeTransientError,
)

pytestmark = pytest.mark.anyio

QUESTION: list[BaseMessage] = [HumanMessage("Hello?")]


async def stream_texts(model: FakeChatModel) -> list[str]:
    """Every non-empty chunk text the model streams for QUESTION, in order.

    LangChain's astream() adds one empty closing chunk (it carries metadata, no text), so empty texts are
    skipped here, exactly as stream_answer() skips them.
    """
    texts: list[str] = []
    async for chunk in model.astream(QUESTION):
        if chunk.text != "":
            texts.append(chunk.text)
    return texts


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any attempt to open a network connection fails the test: the fake must never need one."""

    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("the fake model tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)


async def test_default_script_streams_its_words_in_order() -> None:
    """With no script given, the default reply streams word by word. Input: FakeChatModel() with delay 0."""
    model = FakeChatModel(script=FakeScript(delay_seconds=0))

    texts = await stream_texts(model)

    assert len(texts) > 40
    assert "".join(texts) == "".join(DEFAULT_SCRIPT.chunks)
    assert texts[0] == "This "


async def test_custom_chunks_stream_in_order() -> None:
    """A script's chunks arrive in the order given. Input: chunks ["a", "b", "c"]."""
    model = FakeChatModel(script=FakeScript(chunks=["a", "b", "c"]))

    assert await stream_texts(model) == ["a", "b", "c"]


async def test_delay_waits_before_each_chunk() -> None:
    """delay_seconds is waited before every chunk. Input: 3 chunks, 0.05 s apart (about 0.15 s in total)."""
    model = FakeChatModel(script=FakeScript(chunks=["a", "b", "c"], delay_seconds=0.05))

    started = time.perf_counter()
    await stream_texts(model)
    elapsed = time.perf_counter() - started

    assert 0.13 <= elapsed < 1.0


@pytest.mark.parametrize(
    ("failure", "error_type"),
    [("transient", FakeTransientError), ("rate_limit", FakeRateLimitError), ("general", FakeModelError)],
)
async def test_failure_at_a_chunk_raises_the_chosen_error(failure: FailureKind, error_type: type[Exception]) -> None:
    """fail_at_chunk=1 yields the first chunk, then raises the scripted error. Input: chunks a, b, c."""
    script = FakeScript(chunks=["a", "b", "c"], fail_at_chunk=1, failure=failure)
    model = FakeChatModel(script=script)
    received: list[str] = []

    with pytest.raises(error_type):
        async for chunk in model.astream(QUESTION):
            received.append(chunk.text)

    assert received == ["a"]


async def test_failure_at_chunk_zero_fails_before_any_text() -> None:
    """fail_at_chunk=0 raises before anything is streamed. Input: chunks a, b with fail_at_chunk=0."""
    model = FakeChatModel(script=FakeScript(chunks=["a", "b"], fail_at_chunk=0, failure="transient"))

    with pytest.raises(FakeTransientError):
        await stream_texts(model)


async def test_failing_calls_limits_how_many_calls_fail() -> None:
    """failing_calls=2 fails the first two calls and lets the third succeed. Input: three calls in a row."""
    script = FakeScript(chunks=["ok"], fail_at_chunk=0, failure="transient", failing_calls=2)
    model = FakeChatModel(script=script)

    for _ in range(2):
        with pytest.raises(FakeTransientError):
            await stream_texts(model)

    assert await stream_texts(model) == ["ok"]
    assert model.calls_made == 3


async def test_inputs_are_recorded_per_call() -> None:
    """received_inputs keeps the messages of every call, so tests can check the model input. Input: two calls."""
    model = FakeChatModel(script=FakeScript(chunks=["x"]))

    await stream_texts(model)
    await stream_texts(model)

    assert len(model.received_inputs) == 2
    assert model.received_inputs[0][0].text == "Hello?"


async def test_invoke_joins_the_chunks() -> None:
    """The non-streaming path returns the whole reply at once. Input: chunks ["Hel", "lo"]."""
    model = FakeChatModel(script=FakeScript(chunks=["Hel", "lo"]))

    reply = await model.ainvoke(QUESTION)

    assert reply.text == "Hello"
