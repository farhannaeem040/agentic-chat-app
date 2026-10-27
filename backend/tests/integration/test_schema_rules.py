"""Rules the database enforces (001: FR-025, FR-026; 002: FR-017, FR-020). Rules: both data-model.md files.

A synchronous Session on the same models avoids clashing with the TestClient's event loop.
"""

import uuid
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.models import DEV_USER_ID, Message, Thread, User


@pytest.fixture
def session(test_database: Settings) -> Iterator[Session]:
    engine = create_engine(test_database.sync_database_url, poolclass=NullPool)
    with Session(engine) as db_session:
        yield db_session
    engine.dispose()


def new_thread(session: Session) -> Thread:
    thread = Thread(owner_id=DEV_USER_ID)
    session.add(thread)
    session.flush()
    return thread


def assert_rejected(session: Session, row: object) -> None:
    session.add(row)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_deleting_a_thread_deletes_its_messages(session: Session) -> None:
    """Deleting a thread removes its messages (ON DELETE CASCADE). Input: a thread with a "hi" and an empty reply."""
    thread = new_thread(session)
    session.add_all(
        [
            Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="user", text="hi"),
            Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="assistant"),
        ]
    )
    session.commit()

    session.delete(thread)
    session.commit()

    assert session.scalar(select(func.count()).select_from(Message)) == 0


def test_message_needs_an_existing_thread(session: Session) -> None:
    """A message for a thread that does not exist is rejected. Input: Message(thread_id=<random UUID>, role="user")."""
    assert_rejected(session, Message(owner_id=DEV_USER_ID, thread_id=uuid.uuid4(), role="user"))


def test_client_message_id_is_unique_within_a_thread(session: Session) -> None:
    """A second message with the same client_message_id in one thread is rejected. Input: two messages, one UUID."""
    client_id = uuid.uuid4()
    thread = new_thread(session)
    session.add(Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="user", client_message_id=client_id))
    session.commit()

    assert_rejected(
        session, Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="user", client_message_id=client_id)
    )


def test_same_client_message_id_is_rejected_across_threads_of_one_owner(session: Session) -> None:
    """One owner cannot reuse a client_message_id in another thread (002 FR-020). Input: one UUID in threads A and B."""
    client_id = uuid.uuid4()
    first, second = new_thread(session), new_thread(session)
    session.add(Message(owner_id=DEV_USER_ID, thread_id=first.id, role="user", client_message_id=client_id))
    session.commit()

    assert_rejected(
        session, Message(owner_id=DEV_USER_ID, thread_id=second.id, role="user", client_message_id=client_id)
    )


def test_two_owners_may_use_the_same_client_message_id(session: Session) -> None:
    """Uniqueness is per owner: another user may use the same ID. Input: one UUID, the dev user and a second user."""
    other_user = User(login_identifier="other", display_name="Other User")
    session.add(other_user)
    session.flush()
    other_thread = Thread(owner_id=other_user.id)
    session.add(other_thread)
    session.flush()
    client_id = uuid.uuid4()
    dev_thread = new_thread(session)

    session.add(Message(owner_id=DEV_USER_ID, thread_id=dev_thread.id, role="user", client_message_id=client_id))
    session.add(Message(owner_id=other_user.id, thread_id=other_thread.id, role="user", client_message_id=client_id))
    session.commit()


def test_message_needs_an_owner(session: Session) -> None:
    """A message without an owner is rejected (002 revision 0002). Input: Message(owner_id=None, ...)."""
    thread = new_thread(session)
    session.commit()

    assert_rejected(session, Message(owner_id=None, thread_id=thread.id, role="user"))


def test_seq_increases_in_insert_order(session: Session) -> None:
    """seq numbers messages in insert order (002 research R8). Input: three messages, flushed one by one."""
    thread = new_thread(session)
    inserted: list[Message] = []
    for text in ["first", "second", "third"]:
        message = Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="user", text=text)
        session.add(message)
        session.flush()  # each INSERT runs now, so each gets the next seq
        inserted.append(message)
    session.commit()

    numbers = [message.seq for message in inserted]
    assert numbers == sorted(numbers)
    assert len(set(numbers)) == 3


def test_messages_without_client_id_never_collide(session: Session) -> None:
    """Many messages with no client_message_id fit in one thread. Input: two assistant messages, both NULL."""
    thread = new_thread(session)
    session.add_all(
        [
            Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="assistant"),
            Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="assistant"),
        ]
    )
    session.commit()


def test_thread_needs_an_owner(session: Session) -> None:
    """A thread without an owner is rejected. Input: Thread(owner_id=None)."""
    assert_rejected(session, Thread(owner_id=None))


def test_thread_owner_must_exist(session: Session) -> None:
    """A thread whose owner is not a real user is rejected. Input: Thread(owner_id=<random UUID>)."""
    assert_rejected(session, Thread(owner_id=uuid.uuid4()))


def test_login_identifier_is_unique_regardless_of_case(session: Session) -> None:
    """A login identifier that differs only in case is rejected. Input: User(login_identifier="DEV") next to "dev"."""
    assert_rejected(session, User(login_identifier="DEV", display_name="Shouting Dev"))


@pytest.mark.parametrize(
    "make_row",
    [
        lambda thread: Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="system"),
        lambda thread: Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="user", status="done"),
        lambda thread: Thread(owner_id=DEV_USER_ID, title_source="auto"),
    ],
    ids=["role", "status", "title_source"],
)
def test_values_outside_the_allowed_set_are_rejected(session: Session, make_row: Callable[[Thread], object]) -> None:
    """Check constraints reject unknown values. Input: role="system", status="done", title_source="auto"."""
    thread = new_thread(session)
    session.commit()

    assert_rejected(session, make_row(thread))


def test_relationships_load_only_when_asked(session: Session) -> None:
    """thread.messages raises unless loaded with selectinload. Input: a thread with one "hi" message."""
    thread_id = new_thread(session).id
    session.add(Message(owner_id=DEV_USER_ID, thread_id=thread_id, role="user", text="hi"))
    session.commit()
    session.expunge_all()

    plain = session.scalars(select(Thread).where(Thread.id == thread_id)).one()
    with pytest.raises(InvalidRequestError):
        _ = plain.messages
    session.expunge_all()

    # Like .Include(t => t.Messages) in EF Core.
    loaded = session.scalars(select(Thread).where(Thread.id == thread_id).options(selectinload(Thread.messages))).one()
    assert [message.text for message in loaded.messages] == ["hi"]
