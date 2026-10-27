"""Message queries (FR-017 to FR-020, FR-025). Rules: specs/002-model-and-stream/data-model.md, "Query functions".

Every function takes the session first and the user ID second, and filters by the message's owner
(Principle IV). The startup repair, the one query across all users, is in app/db/repair.py.
"""

import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Message

CLIENT_ID_CONSTRAINT = "uq_messages_owner_client_message_id"


class DuplicateClientMessageError(Exception):
    """The user already sent a message with this client message ID (FR-020).

    Raised by add_turn when the database refuses the insert, so services/ can react without importing SQLAlchemy.
    """


async def list_thread_messages(session: AsyncSession, user_id: uuid.UUID, thread_id: uuid.UUID) -> list[Message]:
    """All messages of the user's thread, oldest first (ORDER BY seq).

    Inputs: for example (session, DEV_USER_ID, UUID("a1b2...")). Output: for example
    [Message(role="user", text="Hi"), Message(role="assistant", text="Hello!")], or [] for another user's thread.
    """
    # SELECT * FROM messages WHERE thread_id = :thread_id AND owner_id = :user_id ORDER BY seq
    query = select(Message).where(Message.thread_id == thread_id, Message.owner_id == user_id).order_by(Message.seq)
    result = await session.scalars(query)
    return list(result.all())


async def find_user_message(session: AsyncSession, user_id: uuid.UUID, client_message_id: uuid.UUID) -> Message | None:
    """The user's message with this client message ID, in any of the user's threads, or None.

    Inputs: for example (session, DEV_USER_ID, UUID("7b0c...")). Output: the Message, or None if the user never
    used that ID. Another user's message with the same ID is never returned.
    """
    query = select(Message).where(Message.owner_id == user_id, Message.client_message_id == client_message_id)
    result = await session.scalars(query)
    return result.one_or_none()


async def add_turn(
    session: AsyncSession,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    user_message_id: uuid.UUID,
    assistant_message_id: uuid.UUID,
    text: str,
    client_message_id: uuid.UUID,
    model: str,
    prompt_version: str,
) -> tuple[Message, Message]:
    """Add one turn: the user's message and an empty assistant message that will stream (FR-018). The caller commits.

    Workflow:
        1. Add the user message (status complete, the text exactly as sent, the client message ID).
        2. Flush it, so it is inserted first and gets the lower seq.
        3. Add the assistant message (status streaming, empty text, model name and prompt version).
        4. If the database refuses the client message ID as already used by this user, raise
           DuplicateClientMessageError. Any other database error is raised unchanged.

    Inputs: for example (session, DEV_USER_ID, thread_id, user_message_id, assistant_message_id, "Hi", UUID("7b0c..."),
    "qwen3.5:4b", "system-v1"). Output: (user_message, assistant_message), both flushed.
    """
    user_message = Message(
        id=user_message_id,
        thread_id=thread_id,
        owner_id=user_id,
        role="user",
        text=text,
        status="complete",
        client_message_id=client_message_id,
    )
    assistant_message = Message(
        id=assistant_message_id,
        thread_id=thread_id,
        owner_id=user_id,
        role="assistant",
        text="",
        status="streaming",
        model=model,
        prompt_version=prompt_version,
    )
    try:
        session.add(user_message)
        await session.flush()  # INSERT the user message now: it gets the lower seq
        session.add(assistant_message)
        await session.flush()  # INSERT the assistant message
    except IntegrityError as error:  # a database constraint refused the insert
        if _constraint_name(error) == CLIENT_ID_CONSTRAINT:  # the client message ID was used before
            raise DuplicateClientMessageError(str(client_message_id)) from error
        raise  # some other constraint: a real error, not a duplicate
    return user_message, assistant_message


async def save_assistant_text(session: AsyncSession, user_id: uuid.UUID, message_id: uuid.UUID, text: str) -> None:
    """Save the text streamed so far on a message that is still streaming (FR-019). The caller commits.

    Inputs: for example (session, DEV_USER_ID, assistant_message_id, "The capital "). Output: none. A message that
    already has a final status, or belongs to another user, is left unchanged.
    """
    # UPDATE messages SET text = :text WHERE id = :id AND owner_id = :user_id AND status = 'streaming'
    statement = (
        update(Message)
        .where(Message.id == message_id, Message.owner_id == user_id, Message.status == "streaming")
        .values(text=text)
    )
    await session.execute(statement)


async def finish_assistant_message(
    session: AsyncSession, user_id: uuid.UUID, message_id: uuid.UUID, text: str, status: str
) -> None:
    """Save the full text and the one final status of a streaming message (FR-019, FR-025). The caller commits.

    Inputs: for example (session, DEV_USER_ID, assistant_message_id, "The capital of France is Paris.", "complete").
    Status is "complete", "stopped" or "error". Output: none. Only a message still in status streaming changes, so a
    final status is never overwritten.
    """
    statement = (
        update(Message)
        .where(Message.id == message_id, Message.owner_id == user_id, Message.status == "streaming")
        .values(text=text, status=status)
    )
    await session.execute(statement)


def _constraint_name(error: IntegrityError) -> str | None:
    """The name of the constraint that failed, from PostgreSQL's error details.

    Input: the IntegrityError SQLAlchemy raised. Output: for example "uq_messages_owner_client_message_id", or None.
    """
    driver_error = error.orig  # the psycopg error underneath, for example psycopg.errors.UniqueViolation
    diagnostics = getattr(driver_error, "diag", None)  # PostgreSQL's details about the error
    if diagnostics is None:
        return None
    name: str | None = diagnostics.constraint_name  # "uq_messages_owner_client_message_id"
    return name
