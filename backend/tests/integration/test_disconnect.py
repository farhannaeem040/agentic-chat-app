"""A dropped connection cancels the run and keeps the partial text as error (FR-023, FR-025, SC-007).

Driven over raw ASGI so the test can close the connection mid-stream (research R5, R12).
"""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatGenerationChunk

from app.core.config import Settings
from app.llm.fake import FakeChatModel, FakeScript
from tests.conftest import LogLines
from tests.helpers.asgi_stream import lifespan_app, open_stream
from tests.helpers.chat import STREAM_PATH, SavedMessage, message_body, saved_message, use_model, use_script

pytestmark = pytest.mark.anyio


class CountingFakeChatModel(FakeChatModel):
    """The fake model, also counting the text chunks it has handed over."""

    yielded: int = 0

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        async for chunk in super()._astream(messages, stop, run_manager, **kwargs):
            if chunk.text != "":
                self.yielded += 1
            yield chunk


async def wait_for_final_status(settings: Settings, message_id: uuid.UUID, timeout: float) -> SavedMessage:
    """Read the message until it leaves status streaming, or give up after timeout seconds."""
    deadline = time.perf_counter() + timeout
    while True:
        message = await asyncio.to_thread(saved_message, settings, message_id)
        if message.status != "streaming":
            return message
        if time.perf_counter() > deadline:
            raise AssertionError(f"message still streaming after {timeout} s")
        await asyncio.sleep(0.05)


@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_closing_the_connection_cancels_the_run(
    test_database: Settings, log_lines: LogLines, spec_version: str
) -> None:
    """Disconnect after 3 deltas: cancelled within 2 s, the model stops, partial text saved as error (US4 scenario 5).

    Input: 40 chunks 0.1 s apart. With spec_version 2.3 Starlette notices the disconnect; with 2.4 it does not,
    and the route's own is_disconnected() guard must (research R5).
    """
    model = CountingFakeChatModel(script=FakeScript(chunks=[f"w{index} " for index in range(40)], delay_seconds=0.1))
    async with lifespan_app(test_database) as app:
        use_model(app, model)
        stream = await open_stream(app, STREAM_PATH, message_body(), spec_version=spec_version)
        started = await stream.next_event()
        assert started is not None
        received: list[str] = []
        for _ in range(3):
            delta = await stream.next_event()
            assert delta is not None
            received.append(delta.data["text"])

        disconnected_at = time.perf_counter()
        await stream.disconnect()
        saved = await wait_for_final_status(test_database, uuid.UUID(started.data["assistant_message_id"]), 2.0)
        cancelled_within = time.perf_counter() - disconnected_at
        yielded_after_cancel = model.yielded
        await asyncio.sleep(0.3)
        await stream.close()

    assert cancelled_within < 2.0
    assert saved.status == "error"
    assert saved.text.startswith("".join(received))
    assert model.yielded == yielded_after_cancel  # the provider stream was closed: no more chunks
    ended = [line for line in log_lines() if line["message"] == "run ended"]
    assert ended[-1]["end_reason"] == "disconnect"
    assert ended[-1]["status"] == "error"


async def test_disconnect_racing_completion_gives_exactly_one_final_status(
    test_database: Settings, log_lines: LogLines
) -> None:
    """Disconnect right as the run completes: one final status, never changed, one run ended line (FR-025).

    Input: 20 runs of a 2-chunk script with no delay, each disconnected after its last text_delta.
    """
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=["a", "b"]))
        for _ in range(20):
            stream = await open_stream(app, STREAM_PATH, message_body())
            started = await stream.next_event()
            assert started is not None
            for _ in range(2):
                assert (await stream.next_event()) is not None  # the two text_delta events
            await stream.disconnect()
            message_id = uuid.UUID(started.data["assistant_message_id"])
            first_status = (await wait_for_final_status(test_database, message_id, 2.0)).status
            await stream.close()
            await asyncio.sleep(0.05)

            assert first_status in ("complete", "error")
            assert saved_message(test_database, message_id).status == first_status
            run_ended = [
                line
                for line in log_lines()
                if line["message"] == "run ended" and line["run_id"] == started.data["run_id"]
            ]
            assert len(run_ended) == 1
