"""A repeated client message ID never creates a second message or thread (FR-020, SC-004).

Clarified 2026-10-26: once the first run has ended, a repeat is 409 duplicate_message with the existing IDs;
while it is still running, the repeat is 409 run_active. Contract: specs/002-model-and-stream/contracts/http-api.md.
"""

import asyncio
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.models import Message, Thread, User
from app.llm.fake import FakeScript
from app.main import create_app
from tests.helpers.asgi_stream import lifespan_app, open_stream
from tests.helpers.chat import STREAM_PATH, count_threads, message_body, parse_events, saved_messages, send, use_script


@pytest.fixture
def chat_client(test_database: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_database)) as client:
        use_script(client.app, FakeScript(chunks=["ok"]))
        yield client


def user_messages(settings: Settings) -> int:
    return len([message for message in saved_messages(settings) if message.role == "user"])


def test_a_repeat_after_the_run_ended_is_a_duplicate_with_the_existing_ids(chat_client: TestClient) -> None:
    """The repeat answers 409 duplicate_message, pointing at the saved message (US3 scenario 4).

    Input: the same body sent twice; the first stream has ended.
    """
    body = message_body("Hello")
    first = parse_events(send(chat_client, body).text)[0][1]

    response = send(chat_client, body)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "duplicate_message"
    assert error["message"] == "This message was already sent."
    assert error["details"] == {"thread_id": first["thread_id"], "user_message_id": first["user_message_id"]}
    assert len(saved_messages(chat_client.app.state.settings)) == 2


def test_ten_repeats_leave_exactly_one_user_message(chat_client: TestClient) -> None:
    """SC-004: sending the same client message ID 10 times leaves one user message and one thread."""
    body = message_body("Hello")
    settings = chat_client.app.state.settings

    for _ in range(10):
        send(chat_client, body)

    assert user_messages(settings) == 1
    assert count_threads(settings) == 1


def test_a_repeat_in_another_thread_is_still_a_duplicate(chat_client: TestClient) -> None:
    """The ID is unique per user, not per thread (spec edge case). Input: the ID reused with another thread's ID."""
    client_id = uuid.uuid4()
    send(chat_client, message_body("First", client_message_id=client_id))
    other = parse_events(send(chat_client, message_body("Other thread")).text)[0][1]

    response = send(
        chat_client, message_body("Again", thread_id=uuid.UUID(other["thread_id"]), client_message_id=client_id)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate_message"


@pytest.mark.anyio
async def test_a_repeat_while_the_first_run_streams_is_run_active(test_database: Settings) -> None:
    """While the first run is still streaming, the repeat is refused like any second send (spec edge case).

    Input: a slow first send, then the same body again before it ends.
    """
    body = message_body("Hello")
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=[f"w{index} " for index in range(20)], delay_seconds=0.05))
        first = await open_stream(app, STREAM_PATH, body)
        assert (await first.next_event()) is not None  # run_started: the turn is saved

        repeat = await open_stream(app, STREAM_PATH, body)
        await repeat.close()

        assert repeat.status == 409
        assert repeat.json()["error"]["code"] == "run_active"
        events = await first.all_events()
        await first.close()
        assert events[-1].name == "done"

    assert user_messages(test_database) == 1


@pytest.mark.anyio
async def test_two_identical_first_sends_at_once_make_one_thread(test_database: Settings) -> None:
    """Two identical first sends racing each other: the database's unique constraint lets only one through.

    Input: the same body (no thread ID) sent twice at the same moment.
    """
    body = message_body("Hello")
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=["ok"]))
        streams = await asyncio.gather(
            open_stream(app, STREAM_PATH, body),
            open_stream(app, STREAM_PATH, body),
        )
        for stream in streams:
            await stream.all_events()
            await stream.close()

    statuses = sorted(stream.status for stream in streams)
    assert statuses == [200, 409]
    refused = next(stream for stream in streams if stream.status == 409)
    assert refused.json()["error"]["code"] in ("duplicate_message", "run_active")
    assert user_messages(test_database) == 1
    assert count_threads(test_database) == 1


def test_another_user_may_use_the_same_client_message_id(chat_client: TestClient) -> None:
    """Uniqueness is per user: another user's message with the same ID does not block this one."""
    settings = chat_client.app.state.settings
    client_id = uuid.uuid4()
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        other = User(login_identifier=f"other-{uuid.uuid4().hex[:8]}", display_name="Other User")
        session.add(other)
        session.flush()
        thread = Thread(owner_id=other.id)
        session.add(thread)
        session.flush()
        session.add(Message(owner_id=other.id, thread_id=thread.id, role="user", client_message_id=client_id))
        session.commit()
    engine.dispose()

    response = send(chat_client, message_body("Mine", client_message_id=client_id))

    assert response.status_code == 200
    assert parse_events(response.text)[-1] == ("done", {"status": "complete"})
