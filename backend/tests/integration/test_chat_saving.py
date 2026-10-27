"""Saving the thread and both messages of every send (FR-017 to FR-019, SC-004).

Rules: specs/002-model-and-stream/data-model.md, "Message lifecycle in this feature".
"""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.models import DEV_USER_ID, Thread, User
from app.llm.fake import FakeScript
from app.main import create_app
from app.services import runs
from tests.helpers.asgi_stream import lifespan_app, open_stream
from tests.helpers.chat import (
    STREAM_PATH,
    count_threads,
    joined_text,
    message_body,
    parse_events,
    saved_message,
    saved_messages,
    send,
    use_script,
)


@pytest.fixture
def chat_client(test_database: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_database)) as client:
        yield client


def thread_row(settings: Settings, thread_id: uuid.UUID) -> tuple[uuid.UUID, datetime]:
    """(owner_id, last_activity_at) of a saved thread."""
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        thread = session.get(Thread, thread_id)
        assert thread is not None
        result = (thread.owner_id, thread.last_activity_at)
    engine.dispose()
    return result


def other_users_thread(settings: Settings) -> uuid.UUID:
    """A thread that belongs to a second user, not the development user."""
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        other = User(login_identifier=f"other-{uuid.uuid4().hex[:8]}", display_name="Other User")
        session.add(other)
        session.flush()
        thread = Thread(owner_id=other.id)
        session.add(thread)
        session.commit()
        thread_id = thread.id
    engine.dispose()
    return thread_id


def test_a_send_saves_the_thread_and_both_messages(chat_client: TestClient) -> None:
    """A new thread owned by the development user, a complete user message and a complete answer (US3 scenario 1).

    Input: "  What is 2+2?  " with no thread ID; fake chunks "Four", ".".
    """
    use_script(chat_client.app, FakeScript(chunks=["Four", "."]))
    client_id = uuid.uuid4()
    settings = chat_client.app.state.settings

    events = parse_events(send(chat_client, message_body("  What is 2+2?  ", client_message_id=client_id)).text)
    started = events[0][1]

    owner_id, _ = thread_row(settings, uuid.UUID(started["thread_id"]))
    assert owner_id == DEV_USER_ID
    user_message = saved_message(settings, uuid.UUID(started["user_message_id"]))
    assistant = saved_message(settings, uuid.UUID(started["assistant_message_id"]))
    assert (user_message.role, user_message.status, user_message.text) == ("user", "complete", "  What is 2+2?  ")
    assert user_message.client_message_id == client_id
    assert (assistant.role, assistant.status, assistant.text) == ("assistant", "complete", joined_text(events))
    assert (assistant.model, assistant.prompt_version) == ("fake-scripted", "system-v1")
    assert count_threads(settings) == 1


def test_a_send_to_an_existing_thread_moves_its_last_activity(chat_client: TestClient) -> None:
    """Every send updates the thread's last activity time (FR-018). Input: two sends to one thread."""
    use_script(chat_client.app, FakeScript(chunks=["ok"]))
    settings = chat_client.app.state.settings
    first = parse_events(send(chat_client, message_body("First")).text)
    thread_id = uuid.UUID(first[0][1]["thread_id"])
    _, first_activity = thread_row(settings, thread_id)

    send(chat_client, message_body("Second", thread_id=thread_id))

    _, second_activity = thread_row(settings, thread_id)
    assert second_activity > first_activity
    assert count_threads(settings) == 1


@pytest.mark.anyio
async def test_the_answer_is_saved_as_it_grows(test_database: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """During a run the answer is streaming and its saved text is a prefix of what was sent (US3 scenario 2).

    Input: 30 chunks 0.1 s apart, the save interval lowered to 0.2 s; the database read after 6 deltas.
    """
    monkeypatch.setattr(runs, "SAVE_INTERVAL_SECONDS", 0.2)
    async with lifespan_app(test_database) as app:
        use_script(app, FakeScript(chunks=[f"w{index} " for index in range(30)], delay_seconds=0.1))
        stream = await open_stream(app, STREAM_PATH, message_body())
        started = await stream.next_event()
        assert started is not None
        received: list[str] = []
        for _ in range(6):
            delta = await stream.next_event()
            assert delta is not None
            received.append(delta.data["text"])

        saved = await asyncio.to_thread(saved_message, test_database, uuid.UUID(started.data["assistant_message_id"]))

        assert saved.status == "streaming"
        assert saved.text != ""
        assert "".join(received).startswith(saved.text)
        await stream.all_events()
        await stream.close()


@pytest.mark.parametrize("whose", ["missing", "another-user"])
def test_a_thread_that_is_not_the_users_is_not_found(chat_client: TestClient, whose: str) -> None:
    """A random thread ID and another user's thread both answer 404, and nothing is saved (US3 scenario 3)."""
    settings = chat_client.app.state.settings
    if whose == "missing":
        thread_id = uuid.uuid4()
    else:
        thread_id = other_users_thread(settings)
    threads_before = count_threads(settings)

    response = send(chat_client, message_body(thread_id=thread_id))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert saved_messages(settings) == []
    assert count_threads(settings) == threads_before


def test_saved_rows_are_found_by_their_owner_only(chat_client: TestClient) -> None:
    """The saved messages carry the development user as owner (Principle IV). Input: one send."""
    use_script(chat_client.app, FakeScript(chunks=["ok"]))
    send(chat_client, message_body())

    engine = create_engine(chat_client.app.state.settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        owners = set(session.scalars(select(Thread.owner_id)).all())
    engine.dispose()
    assert owners == {DEV_USER_ID}
