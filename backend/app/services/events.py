"""The events a run sends to the client (FR-009, FR-010).

Contract: specs/002-model-and-stream/contracts/stream-events.md.

Each event is a small Pydantic model; event_name is the SSE "event:" line and the fields are the "data:" JSON.
A stream that is read to the end has exactly one final event (Done or RunError).
"""

import uuid
from typing import ClassVar, Literal

from pydantic import BaseModel

from app.core.logging import request_id_var

ErrorCategory = Literal["model_error", "rate_limited", "timeout", "internal_error"]

# Fixed, user-safe messages: never provider details, keys or stack traces (FR-010).
ERROR_MESSAGES: dict[ErrorCategory, str] = {
    "model_error": "The model could not answer. Please try again.",
    "rate_limited": "The model provider is busy right now. Please wait a moment and try again.",
    "timeout": "The answer took too long and was stopped. The partial answer was kept.",
    "internal_error": "Something went wrong. Please quote the reference if you report it.",
}


class RunStarted(BaseModel):
    """The first event: the IDs the client needs to follow and stop this run."""

    # ClassVar: belongs to the class, not to each event, like a C# static field. It is not part of the JSON.
    event_name: ClassVar[str] = "run_started"
    is_final: ClassVar[bool] = False

    run_id: uuid.UUID
    thread_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID


class TextDelta(BaseModel):
    """A fragment of the answer. Joining every fragment gives the saved text."""

    event_name: ClassVar[str] = "text_delta"
    is_final: ClassVar[bool] = False

    text: str


class Done(BaseModel):
    """The final event when the run finished or was stopped."""

    event_name: ClassVar[str] = "done"
    is_final: ClassVar[bool] = True

    status: Literal["complete", "stopped"]


class RunError(BaseModel):
    """The final event when the run failed after the stream opened."""

    event_name: ClassVar[str] = "error"
    is_final: ClassVar[bool] = True

    category: ErrorCategory
    message: str
    request_id: str | None


RunEvent = RunStarted | TextDelta | Done | RunError


def make_run_error(category: ErrorCategory) -> RunError:
    """The error event for a category, with its fixed message and the current request ID.

    Input: for example "timeout". Output: RunError(category="timeout", message="The answer took too long ...",
    request_id="3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"). The run task inherits the request's ID (contracts/log-format.md).
    """
    return RunError(category=category, message=ERROR_MESSAGES[category], request_id=request_id_var.get())
