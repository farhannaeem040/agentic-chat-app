"""Query functions in app/db/threads.py and app/db/messages.py (FR-017 to FR-020, FR-025).

Rules: specs/002-model-and-stream/data-model.md, "Query functions". Every function filters by the owner
(Principle IV), so another user's rows behave exactly like missing ones.
"""

import uuid
from collections.abc import AsyncIterator

import pytest

from app.core.config import Settings
from app.db.messages import (
    DuplicateClientMessageError,
    add_turn,
    find_user_message,
    finish_assistant_message,
    list_thread_messages,
    save_assistant_text,
)
from app.db.models import DEV_USER_ID, Message, User
from app.db.session import dispose_engine, init_engine, new_session
from app.db.threads import add_thread, get_thread, touch_thread

pytestmark = pytest.mark.anyio


@pytest.fixture
async def database(test_database: Settings) -> AsyncIterator[None]:
    """Start the async engine on the test database for one test, then close it."""
    init_engine(test_database)
    yield
    await dispose_engine()


async def make_other_user() -> uuid.UUID:
    """A second user, so tests can check that one user never sees another's rows."""
    async with new_session() as session:
        other = User(login_identifier=f"other-{uuid.uuid4().hex[:8]}", display_name="Other User")
        session.add(other)
        await session.commit()
        return other.id


async def make_turn(thread_id: uuid.UUID, text: str = "hello") -> tuple[Message, Message]:
    """Save a new thread (if needed) and one turn for the development user."""
    async with new_session() as session:
        if await get_thread(session, DEV_USER_ID, thread_id) is None:
            await add_thread(session, DEV_USER_ID, thread_id)
        turn = await add_turn(
            session,
            user_id=DEV_USER_ID,
            thread_id=thread_id,
            user_message_id=uuid.uuid4(),
            assistant_message_id=uuid.uuid4(),
            text=text,
            client_message_id=uuid.uuid4(),
            model="fake-scripted",
            prompt_version="system-v1",
        )
        await session.commit()
        return turn


async def test_get_thread_returns_none_for_missing_and_other_users_threads(database: None) -> None:
    """get_thread finds the owner's thread only. Input: a dev-user thread, a random ID, and another user asking."""
    thread_id = uuid.uuid4()
    await make_turn(thread_id)
    other_user = await make_other_user()

    async with new_session() as session:
        assert await get_thread(session, DEV_USER_ID, thread_id) is not None
        assert await get_thread(session, DEV_USER_ID, uuid.uuid4()) is None
        assert await get_thread(session, other_user, thread_id) is None


async def test_touch_thread_moves_last_activity_forward(database: None) -> None:
    """touch_thread sets last_activity_at to now. Input: a thread, then touch_thread in a later transaction."""
    thread_id = uuid.uuid4()
    await make_turn(thread_id)
    async with new_session() as session:
        thread = await get_thread(session, DEV_USER_ID, thread_id)
        assert thread is not None
        before = thread.last_activity_at

    async with new_session() as session:
        thread = await get_thread(session, DEV_USER_ID, thread_id)
        assert thread is not None
        await touch_thread(session, thread)
        await session.commit()

    async with new_session() as session:
        thread = await get_thread(session, DEV_USER_ID, thread_id)
        assert thread is not None
        assert thread.last_activity_at > before


async def test_add_turn_saves_both_messages_with_the_given_ids(database: None) -> None:
    """add_turn saves the user message and a streaming assistant message, in that order.

    Input: add_turn with chosen IDs, the text "  hi  " and a client message ID.
    """
    thread_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    client_id = uuid.uuid4()
    async with new_session() as session:
        await add_thread(session, DEV_USER_ID, thread_id)
        await add_turn(
            session,
            user_id=DEV_USER_ID,
            thread_id=thread_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            text="  hi  ",
            client_message_id=client_id,
            model="fake-scripted",
            prompt_version="system-v1",
        )
        await session.commit()

    async with new_session() as session:
        user_message, assistant_message = await list_thread_messages(session, DEV_USER_ID, thread_id)

    assert user_message.id == user_message_id
    assert (user_message.role, user_message.status, user_message.text) == ("user", "complete", "  hi  ")
    assert user_message.client_message_id == client_id
    assert user_message.owner_id == DEV_USER_ID
    assert assistant_message.id == assistant_message_id
    assert (assistant_message.role, assistant_message.status, assistant_message.text) == ("assistant", "streaming", "")
    assert (assistant_message.model, assistant_message.prompt_version) == ("fake-scripted", "system-v1")
    assert assistant_message.client_message_id is None
    assert user_message.seq < assistant_message.seq


async def test_list_thread_messages_keeps_turns_in_order_and_hides_other_users(database: None) -> None:
    """Messages come back in seq order, and never for another user. Input: two turns, then another user asking."""
    thread_id = uuid.uuid4()
    await make_turn(thread_id, "first")
    await make_turn(thread_id, "second")
    other_user = await make_other_user()

    async with new_session() as session:
        messages = await list_thread_messages(session, DEV_USER_ID, thread_id)
        others_view = await list_thread_messages(session, other_user, thread_id)

    roles_and_texts = [(message.role, message.text) for message in messages]
    assert roles_and_texts == [("user", "first"), ("assistant", ""), ("user", "second"), ("assistant", "")]
    assert others_view == []


async def test_find_user_message_searches_every_thread_of_the_user_only(database: None) -> None:
    """find_user_message finds a client ID in any of the user's threads, never another user's.

    Input: a turn in one thread, then a lookup by its client ID as the dev user and as another user.
    """
    user_message, _ = await make_turn(uuid.uuid4())
    other_user = await make_other_user()
    client_id = user_message.client_message_id
    assert client_id is not None

    async with new_session() as session:
        found = await find_user_message(session, DEV_USER_ID, client_id)
        not_found = await find_user_message(session, other_user, client_id)

    assert found is not None
    assert found.id == user_message.id
    assert not_found is None


async def test_add_turn_with_a_used_client_id_raises_duplicate(database: None) -> None:
    """A client message ID used before by the same user is refused, also in another thread.

    Input: a turn in thread A, then add_turn in thread B with the same client message ID.
    """
    user_message, _ = await make_turn(uuid.uuid4())
    used_client_id = user_message.client_message_id
    assert used_client_id is not None
    second_thread = uuid.uuid4()

    async with new_session() as session:
        await add_thread(session, DEV_USER_ID, second_thread)
        await session.commit()

    async with new_session() as session:
        with pytest.raises(DuplicateClientMessageError):
            await add_turn(
                session,
                user_id=DEV_USER_ID,
                thread_id=second_thread,
                user_message_id=uuid.uuid4(),
                assistant_message_id=uuid.uuid4(),
                text="again",
                client_message_id=used_client_id,
                model="fake-scripted",
                prompt_version="system-v1",
            )


async def test_save_and_finish_change_only_a_streaming_message(database: None) -> None:
    """The text grows while streaming; once final, the status and text never change again.

    Input: save "Hel", finish with "Hello" as complete, then try to finish again as stopped and to save "changed".
    """
    _, assistant_message = await make_turn(uuid.uuid4())

    async with new_session() as session:
        await save_assistant_text(session, DEV_USER_ID, assistant_message.id, "Hel")
        await session.commit()
    async with new_session() as session:
        saved = await session.get(Message, assistant_message.id)
        assert saved is not None
        assert (saved.status, saved.text) == ("streaming", "Hel")

    async with new_session() as session:
        await finish_assistant_message(session, DEV_USER_ID, assistant_message.id, "Hello", "complete")
        await session.commit()
    async with new_session() as session:
        await finish_assistant_message(session, DEV_USER_ID, assistant_message.id, "Hello again", "stopped")
        await save_assistant_text(session, DEV_USER_ID, assistant_message.id, "changed")
        await session.commit()

    async with new_session() as session:
        final = await session.get(Message, assistant_message.id)
    assert final is not None
    assert (final.status, final.text) == ("complete", "Hello")


async def test_save_and_finish_ignore_another_users_message(database: None) -> None:
    """Another user cannot change the dev user's message. Input: finish_assistant_message as another user."""
    _, assistant_message = await make_turn(uuid.uuid4())
    other_user = await make_other_user()

    async with new_session() as session:
        await finish_assistant_message(session, other_user, assistant_message.id, "hijacked", "complete")
        await session.commit()

    async with new_session() as session:
        unchanged = await session.get(Message, assistant_message.id)
    assert unchanged is not None
    assert (unchanged.status, unchanged.text) == ("streaming", "")
