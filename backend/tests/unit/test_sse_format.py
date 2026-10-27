"""The Server-Sent Events wire format (FR-009, FR-010).

Contract: specs/002-model-and-stream/contracts/stream-events.md.
"""

import json
import uuid

from app.api.chat import format_event
from app.services.events import Done, RunError, RunStarted, TextDelta


def test_run_started_is_one_event_with_four_ids() -> None:
    """run_started carries the run, thread and both message IDs as strings. Input: four UUIDs."""
    ids = [uuid.uuid4() for _ in range(4)]
    event = RunStarted(run_id=ids[0], thread_id=ids[1], user_message_id=ids[2], assistant_message_id=ids[3])

    text = format_event(event)

    assert text.startswith("event: run_started\ndata: ")
    assert text.endswith("\n\n")
    data = json.loads(text.split("data: ", 1)[1])
    assert data == {
        "run_id": str(ids[0]),
        "thread_id": str(ids[1]),
        "user_message_id": str(ids[2]),
        "assistant_message_id": str(ids[3]),
    }


def test_a_newline_in_the_text_stays_on_one_data_line() -> None:
    """JSON escapes the newline, so data: is always a single line. Input: TextDelta(text="line one\\nline two")."""
    text = format_event(TextDelta(text="line one\nline two"))

    lines = text.split("\n")
    assert lines[0] == "event: text_delta"
    assert lines[1].startswith("data: ")
    assert lines[2:] == ["", ""]  # the blank line that ends the event
    assert json.loads(lines[1].removeprefix("data: ")) == {"text": "line one\nline two"}


def test_done_and_error_payloads_match_the_contract() -> None:
    """done has only status; error has category, message and request_id. Input: Done("stopped"), a RunError."""
    done = format_event(Done(status="stopped"))
    error = format_event(RunError(category="timeout", message="Too slow.", request_id="req-1"))

    assert done == 'event: done\ndata: {"status": "stopped"}\n\n'
    assert error.startswith("event: error\n")
    assert json.loads(error.split("data: ", 1)[1]) == {
        "category": "timeout",
        "message": "Too slow.",
        "request_id": "req-1",
    }


def test_only_done_and_error_are_final() -> None:
    """The stream ends after done or error and nothing else (FR-009)."""
    assert Done.is_final is True
    assert RunError.is_final is True
    assert TextDelta.is_final is False
    assert RunStarted.is_final is False
