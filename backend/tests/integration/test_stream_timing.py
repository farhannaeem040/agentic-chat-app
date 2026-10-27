"""Latency the backend adds: run_started within 500 ms, each delta within 150 ms of its chunk (FR-014, SC-002).

Driven over raw ASGI (tests/helpers/asgi_stream.py) so each event's arrival time is real, not collected at the end.
Model latency is excluded, as in NFR-PRF-001 and NFR-PRF-002: the fake answers at once or on a fixed delay.
"""

import time
from collections.abc import AsyncIterator
from typing import Any

import pytest
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatGenerationChunk

from app.core.config import Settings
from app.llm.fake import FakeChatModel, FakeScript
from tests.helpers.asgi_stream import lifespan_app, open_stream
from tests.helpers.chat import STREAM_PATH, message_body, use_model, use_script

pytestmark = pytest.mark.anyio


def percentile_95(values: list[float]) -> float:
    """The value below which 95% of the values fall."""
    ordered = sorted(values)
    index = round(0.95 * (len(ordered) - 1))
    return ordered[index]


class TimedFakeChatModel(FakeChatModel):
    """The fake model, also recording when it hands over each chunk."""

    yielded_at: list[float] = []

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        async for chunk in super()._astream(messages, stop, run_manager, **kwargs):
            if chunk.text != "":  # the closing chunk has no text and no matching text_delta
                self.yielded_at.append(time.perf_counter())
            yield chunk


async def test_run_started_arrives_within_500_ms(test_database: Settings) -> None:
    """In 95 of 100 sends, run_started arrives within 500 ms of the request (SC-002). Input: 100 one-chunk replies."""
    waits: list[float] = []
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=["ok"]))
        for _ in range(100):
            sent_at = time.perf_counter()
            stream = await open_stream(app, STREAM_PATH, message_body())
            first = await stream.next_event()
            await stream.all_events()
            await stream.close()
            assert first is not None
            assert first.name == "run_started"
            waits.append(first.received_at - sent_at)

    assert percentile_95(waits) < 0.5


async def test_each_delta_follows_its_chunk_within_150_ms(test_database: Settings) -> None:
    """The backend adds at most 150 ms (p95) between a model chunk and its text_delta (FR-014).

    Input: 20 chunks, 0.02 s apart, with the time each chunk left the model recorded.
    """
    model = TimedFakeChatModel(script=FakeScript(chunks=[f"c{index} " for index in range(20)], delay_seconds=0.02))
    model.yielded_at = []
    async with lifespan_app(test_database) as app:
        use_model(app, model)
        stream = await open_stream(app, STREAM_PATH, message_body())
        events = await stream.all_events()
        await stream.close()

    deltas = [event for event in events if event.name == "text_delta"]
    assert len(deltas) == 20
    gaps = [delta.received_at - yielded for delta, yielded in zip(deltas, model.yielded_at, strict=True)]
    assert percentile_95(gaps) < 0.15
