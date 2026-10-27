"""Startup repair of answers that were still streaming when the backend stopped (FR-024, NFR-REL-001).

Rules: specs/002-model-and-stream/research.md R9. Synchronous like app/db/migrate.py: it runs once in
__main__.run(), right after the migrations and before anything is served.
"""

from sqlalchemy import create_engine, update
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.models import Message


def repair_interrupted_messages(settings: Settings) -> int:
    """Mark every message still in status streaming as error, keeping its saved text, and return how many.

    With one backend process (ASM-002), a streaming message at startup belongs to a run that died with the previous
    process. Marking it error means an interrupted run never blocks its thread and keeps its partial text.

    This is the one query not scoped to a user (Constitution Check, exception 2): an operational repair of every
    user's rows at startup, with no request and no user.

    Input: the settings, for example with postgres_host="db". Output: the number of messages changed, for example 1.
    Raises on a database error; run() then logs "interrupted runs repair failed" and exits with code 1.
    """
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)  # one short-lived connection
    try:
        with engine.begin() as connection:  # one transaction, committed at the end of the block
            # UPDATE messages SET status = 'error' WHERE status = 'streaming'  (text is left as it is)
            statement = update(Message).where(Message.status == "streaming").values(status="error")
            result = connection.execute(statement)
            return result.rowcount
    finally:
        engine.dispose()  # close the connection
