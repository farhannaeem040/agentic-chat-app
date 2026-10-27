"""Thread queries (FR-017, FR-018). Rules: specs/002-model-and-stream/data-model.md, "Query functions".

Every function takes the session first and the user ID second, and only ever touches that user's threads
(Principle IV). Another user's thread looks exactly like a missing one.
"""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Thread


async def get_thread(session: AsyncSession, user_id: uuid.UUID, thread_id: uuid.UUID) -> Thread | None:
    """The thread if it exists and belongs to the user, otherwise None.

    Inputs: for example (session, DEV_USER_ID, UUID("a1b2...")). Output: the Thread, or None for a missing
    thread and for another user's thread alike.
    """
    # SELECT * FROM threads WHERE id = :thread_id AND owner_id = :user_id
    query = select(Thread).where(Thread.id == thread_id, Thread.owner_id == user_id)
    result = await session.scalars(query)
    return result.one_or_none()  # Thread(...) or None


async def add_thread(session: AsyncSession, user_id: uuid.UUID, thread_id: uuid.UUID) -> Thread:
    """Add a new thread for the user, with an ID chosen by the caller. The caller commits.

    The ID comes from the caller so the run can be registered for the thread before it is saved
    (research R5). title and title_source stay empty until BE-19.
    Inputs: for example (session, DEV_USER_ID, UUID("a1b2...")). Output: the new Thread, flushed to the database.
    """
    thread = Thread(id=thread_id, owner_id=user_id)  # Thread(id=a1b2..., owner_id=0000...0001, title=None)
    session.add(thread)
    await session.flush()  # INSERT now, so the database fills created_at and last_activity_at
    return thread


async def touch_thread(session: AsyncSession, thread: Thread) -> None:
    """Move the thread's last activity time to now (FR-018). The caller commits.

    Input: a thread loaded with get_thread. Output: none; on commit, last_activity_at becomes the database's now().
    The object in memory keeps its old value; read the thread again to see the new time.
    """
    # UPDATE threads SET last_activity_at = now() WHERE id = :id AND owner_id = :owner_id
    statement = (
        update(Thread)
        .where(Thread.id == thread.id, Thread.owner_id == thread.owner_id)
        .values(last_activity_at=func.now())
    )
    await session.execute(statement)
