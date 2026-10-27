"""One reply per thread at a time, and threads never block each other (FR-022, SC-006).

Driven over raw ASGI so the second send really happens while the first stream is still open.
"""

import asyncio
import time
import uuid

import pytest

from app.core.config import Settings
from app.llm.fake import FakeScript
from tests.helpers.asgi_stream import lifespan_app, open_stream
from tests.helpers.chat import STREAM_PATH, message_body, saved_messages, use_script

pytestmark = pytest.mark.anyio

SLOW_SCRIPT = FakeScript(chunks=[f"w{index} " for index in range(10)], delay_seconds=0.05)


async def test_a_second_send_during_a_run_is_refused_and_the_first_continues(test_database: Settings) -> None:
    """A second message to a busy thread gets 409 run_active and saves nothing (US4 scenario 4, SC-006).

    Input: a first message, then while it streams a second message to the same thread.
    """
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=["ok"]))
        first_turn = await open_stream(app, STREAM_PATH, message_body("First"))
        first_events = await first_turn.all_events()
        await first_turn.close()
        thread_id = uuid.UUID(first_events[0].data["thread_id"])

        use_script(app, SLOW_SCRIPT)
        running = await open_stream(app, STREAM_PATH, message_body("Second", thread_id=thread_id))
        assert (await running.next_event()) is not None  # run_started
        rows_while_running = len(saved_messages(test_database))

        refused = await open_stream(app, STREAM_PATH, message_body("Third", thread_id=thread_id))
        await refused.close()
        running_events = await running.all_events()
        await running.close()

    assert refused.status == 409
    error = refused.json()["error"]
    assert error["code"] == "run_active"
    assert error["message"] == "A reply is already running in this thread. Wait for it to finish or stop it."
    assert len(saved_messages(test_database)) == rows_while_running
    assert running_events[-1].name == "done"
    assert running_events[-1].data == {"status": "complete"}


async def test_a_new_send_is_accepted_right_after_done(test_database: Settings) -> None:
    """The run leaves the registry before done is sent, so the next send never sees it as busy.

    Input: a message, then a second one to the same thread the moment done arrives.
    """
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=["ok"]))
        first = await open_stream(app, STREAM_PATH, message_body("First"))
        first_events = await first.all_events()
        thread_id = uuid.UUID(first_events[0].data["thread_id"])

        second = await open_stream(app, STREAM_PATH, message_body("Second", thread_id=thread_id))
        second_events = await second.all_events()
        await first.close()
        await second.close()

    assert second.status == 200
    assert second_events[-1].name == "done"


async def test_two_threads_stream_at_the_same_time(test_database: Settings) -> None:
    """Runs on different threads do not block each other (US4 scenario 7). Input: two slow runs started together."""
    async with lifespan_app(test_database) as app:
        use_script(app, SLOW_SCRIPT)

        single_started = time.perf_counter()
        alone = await open_stream(app, STREAM_PATH, message_body("Alone"))
        await alone.all_events()
        await alone.close()
        single_duration = time.perf_counter() - single_started

        both_started = time.perf_counter()
        streams = await asyncio.gather(
            open_stream(app, STREAM_PATH, message_body("One")),
            open_stream(app, STREAM_PATH, message_body("Two")),
        )
        all_events = await asyncio.gather(*(stream.all_events() for stream in streams))
        both_duration = time.perf_counter() - both_started
        for stream in streams:
            await stream.close()

    for events in all_events:
        assert events[-1].name == "done"
    assert both_duration < single_duration * 1.5
