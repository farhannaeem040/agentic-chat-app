"""After a restart no message stays streaming, and its partial text is kept (FR-024, SC-007).

Rules: specs/002-model-and-stream/research.md R9. The repair runs in __main__.run() after the migrations;
tests/unit/test_startup.py checks that order.
"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.models import DEV_USER_ID, Message, Thread
from app.db.repair import repair_interrupted_messages
from app.llm.fake import FakeScript
from app.main import create_app
from tests.helpers.chat import message_body, parse_events, saved_message, send, use_script


def insert_interrupted_turn(settings: Settings) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """A thread whose last answer was still streaming when the backend stopped, plus a complete answer elsewhere.

    Output: (thread ID, the interrupted message ID, the complete message ID).
    """
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        thread = Thread(owner_id=DEV_USER_ID)
        other_thread = Thread(owner_id=DEV_USER_ID)
        session.add_all([thread, other_thread])
        session.flush()
        interrupted = Message(
            owner_id=DEV_USER_ID, thread_id=thread.id, role="assistant", text="partial", status="streaming"
        )
        complete = Message(owner_id=DEV_USER_ID, thread_id=other_thread.id, role="assistant", text="done")
        session.add(Message(owner_id=DEV_USER_ID, thread_id=thread.id, role="user", text="Tell me"))
        session.flush()
        session.add_all([interrupted, complete])
        session.commit()
        ids = (thread.id, interrupted.id, complete.id)
    engine.dispose()
    return ids


def test_the_repair_marks_interrupted_answers_as_error_and_keeps_their_text(test_database: Settings) -> None:
    """Every streaming message becomes error with its text; other messages are untouched (US4 scenario 6).

    Input: one streaming answer "partial" and one complete answer; the repair runs twice.
    """
    _, interrupted_id, complete_id = insert_interrupted_turn(test_database)

    assert repair_interrupted_messages(test_database) == 1
    assert repair_interrupted_messages(test_database) == 0

    interrupted = saved_message(test_database, interrupted_id)
    assert (interrupted.status, interrupted.text) == ("error", "partial")
    complete = saved_message(test_database, complete_id)
    assert (complete.status, complete.text) == ("complete", "done")


def test_a_repaired_thread_accepts_a_new_message(test_database: Settings) -> None:
    """After the repair the thread is not blocked: a new message streams to done (US4 scenario 6)."""
    thread_id, _, _ = insert_interrupted_turn(test_database)
    repair_interrupted_messages(test_database)

    with TestClient(create_app(test_database)) as client:
        use_script(client.app, FakeScript(chunks=["ok"]))
        response = send(client, message_body("Go on", thread_id=thread_id))

    assert response.status_code == 200
    events = parse_events(response.text)
    assert events[0][0] == "run_started"
    assert events[-1] == ("done", {"status": "complete"})
