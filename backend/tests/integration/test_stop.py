"""POST /api/v1/threads/{id}/stop (FR-021, FR-025, SC-005).

Contract: specs/002-model-and-stream/contracts/http-api.md.
"""

import asyncio
import time
import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.llm.fake import FakeScript
from app.main import create_app
from tests.helpers.asgi_stream import AsgiStream, lifespan_app, open_stream
from tests.helpers.chat import STREAM_PATH, message_body, parse_events, saved_message, send, use_script
from tests.integration.test_chat_saving import other_users_thread


def stop_path(thread_id: uuid.UUID | str) -> str:
    return f"/api/v1/threads/{thread_id}/stop"


async def call_stop(app: FastAPI, thread_id: uuid.UUID | str) -> AsgiStream:
    """POST stop for the thread and wait for its answer."""
    response = await open_stream(app, stop_path(thread_id))
    await response.close()
    return response


@pytest.fixture
def chat_client(test_database: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_database)) as client:
        yield client


@pytest.mark.anyio
async def test_stop_ends_the_stream_within_a_second_and_keeps_the_text(test_database: Settings) -> None:
    """Stop mid-run: done stopped within 1 s, and the saved text equals what the client saw (SC-005).

    Input: 30 chunks 0.1 s apart; stop after 3 deltas.
    """
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=[f"w{index} " for index in range(30)], delay_seconds=0.1))
        stream = await open_stream(app, STREAM_PATH, message_body())
        started = await stream.next_event()
        assert started is not None
        received: list[str] = []
        for _ in range(3):
            delta = await stream.next_event()
            assert delta is not None
            received.append(delta.data["text"])

        stop_called_at = time.perf_counter()
        stop = await call_stop(app, started.data["thread_id"])
        remaining = await stream.all_events()
        await stream.close()

    assert stop.status == 200
    assert stop.json() == {"stopped": True}
    final = remaining[-1]
    assert (final.name, final.data) == ("done", {"status": "stopped"})
    assert final.received_at - stop_called_at < 1.0
    for event in remaining[:-1]:
        received.append(event.data["text"])
    assistant = saved_message(test_database, uuid.UUID(started.data["assistant_message_id"]))
    assert assistant.status == "stopped"
    assert assistant.text == "".join(received)


def test_stop_with_no_reply_running_changes_nothing(chat_client: TestClient) -> None:
    """Stop on an idle thread succeeds and changes nothing (US4 scenario 2). Input: a thread whose run ended."""
    use_script(chat_client.app, FakeScript(chunks=["ok"]))
    started = parse_events(send(chat_client, message_body()).text)[0][1]

    stop = chat_client.post(stop_path(started["thread_id"]))

    assert stop.status_code == 200
    assert stop.json() == {"stopped": False}
    assistant_id = uuid.UUID(started["assistant_message_id"])
    assert saved_message(chat_client.app.state.settings, assistant_id).status == "complete"


@pytest.mark.parametrize("whose", ["missing", "another-user"])
def test_stop_on_a_thread_that_is_not_the_users_is_not_found(chat_client: TestClient, whose: str) -> None:
    """A random thread and another user's thread both answer 404 (US4 scenario 3)."""
    if whose == "missing":
        thread_id = uuid.uuid4()
    else:
        thread_id = other_users_thread(chat_client.app.state.settings)

    response = chat_client.post(stop_path(thread_id))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_stop_with_a_bad_thread_id_is_a_validation_error(chat_client: TestClient) -> None:
    """The thread ID must be a UUID. Input: POST /api/v1/threads/not-a-uuid/stop."""
    response = chat_client.post(stop_path("not-a-uuid"))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.anyio
async def test_stop_racing_normal_completion_gives_exactly_one_final_status(test_database: Settings) -> None:
    """Stop arriving as the run completes: exactly one final event and status, never both (FR-025).

    Input: 20 runs of a 2-chunk script with no delay, each stopped right after run_started.
    """
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=["a", "b"]))
        for _ in range(20):
            stream = await open_stream(app, STREAM_PATH, message_body())
            started = await stream.next_event()
            assert started is not None
            stop_task = asyncio.create_task(call_stop(app, started.data["thread_id"]))
            events = await stream.all_events()
            stop = await stop_task
            await stream.close()

            finals = [event for event in events if event.name in ("done", "error")]
            assert len(finals) == 1
            assert stop.status == 200
            saved = saved_message(test_database, uuid.UUID(started.data["assistant_message_id"]))
            assert saved.status == finals[0].data["status"]
            assert saved.status in ("complete", "stopped")
            if stop.json() == {"stopped": True}:
                assert saved.status == "stopped"
