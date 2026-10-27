"""POST /api/v1/chat/stream: event order, payloads, errors and limits (FR-008 to FR-016, SC-002, SC-003).

Contracts: specs/002-model-and-stream/contracts/http-api.md and stream-events.md. Every test uses the fake
provider; TestClient collects the whole stream, which is enough when only the final result matters.
"""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.llm import streaming
from app.llm.fake import FakeChatModel, FakeScript
from app.main import create_app
from app.services import runs
from tests.conftest import LogLines
from tests.helpers.chat import (
    STREAM_PATH,
    event_names,
    joined_text,
    message_body,
    parse_events,
    saved_message,
    saved_messages,
    send,
    use_script,
)

MODEL_ERROR_MESSAGE = "The model could not answer. Please try again."
INTERNAL_ERROR_MESSAGE = "Something went wrong. Please quote the reference if you report it."


@pytest.fixture
def chat_client(test_database: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_database)) as client:
        yield client


@pytest.fixture(autouse=True)
def no_retry_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(streaming, "RETRY_DELAYS_SECONDS", (0.0, 0.0))


def test_a_message_streams_run_started_deltas_and_done(chat_client: TestClient) -> None:
    """The happy path: run_started, the deltas of the script, then done complete (US2 scenario 1, SC-002).

    Input: "Hello" with no thread ID, fake chunks "The ", "answer."
    """
    use_script(chat_client.app, FakeScript(chunks=["The ", "answer."]))

    response = send(chat_client, message_body("Hello"))

    assert response.status_code == 200
    events = parse_events(response.text)
    assert event_names(events) == ["run_started", "text_delta", "text_delta", "done"]
    started = events[0][1]
    assert set(started) == {"run_id", "thread_id", "user_message_id", "assistant_message_id"}
    for value in started.values():
        uuid.UUID(value)  # each one is a UUID
    assert joined_text(events) == "The answer."
    assert events[-1] == ("done", {"status": "complete"})


def test_stream_headers_stop_buffering(chat_client: TestClient) -> None:
    """The stream is SSE with headers that stop intermediaries buffering it (FR-013, US2 scenario 7)."""
    use_script(chat_client.app, FakeScript(chunks=["x"]))

    response = send(chat_client, message_body())

    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert response.headers["cache-control"] == "no-cache, no-transform"
    assert response.headers["x-accel-buffering"] == "no"
    assert "x-request-id" in response.headers


def test_an_empty_answer_still_ends_with_done(chat_client: TestClient) -> None:
    """A model that says nothing ends complete with no deltas (spec edge case). Input: chunks []."""
    use_script(chat_client.app, FakeScript(chunks=[]))

    events = parse_events(send(chat_client, message_body()).text)

    assert events[-1] == ("done", {"status": "complete"})
    assert event_names(events) == ["run_started", "done"]


def test_a_model_failure_mid_stream_ends_with_one_error_event(chat_client: TestClient) -> None:
    """Chunks before the failure arrive, then exactly one error event with the request ID (US2 scenario 4).

    Input: chunks a, b, c failing at chunk 2 with a general error; X-Request-ID: chat-check-1.
    """
    use_script(chat_client.app, FakeScript(chunks=["a", "b", "c"], fail_at_chunk=2, failure="general"))

    response = send(chat_client, message_body(), headers={"X-Request-ID": "chat-check-1"})

    events = parse_events(response.text)
    assert event_names(events) == ["run_started", "text_delta", "text_delta", "error"]
    assert events[-1][1] == {"category": "model_error", "message": MODEL_ERROR_MESSAGE, "request_id": "chat-check-1"}
    assistant = saved_message(chat_client.app.state.settings, uuid.UUID(events[0][1]["assistant_message_id"]))
    assert (assistant.status, assistant.text) == ("error", "ab")


def test_an_unreachable_provider_is_retried_then_reported(chat_client: TestClient) -> None:
    """A provider that cannot be reached is tried 3 times, then model_error; the backend keeps serving.

    Input: a script whose every call fails before any text with a transient error (like Ollama not running).
    """
    model = use_script(chat_client.app, FakeScript(chunks=["x"], fail_at_chunk=0, failure="transient"))

    events = parse_events(send(chat_client, message_body()).text)

    assert event_names(events) == ["run_started", "error"]
    assert events[-1][1]["category"] == "model_error"
    assert model.calls_made == 3
    assert chat_client.get("/readyz").status_code == 200


def test_a_rate_limit_has_its_own_category(chat_client: TestClient) -> None:
    """A provider rate limit is reported as rate_limited, not model_error (spec edge case)."""
    use_script(chat_client.app, FakeScript(chunks=["x"], fail_at_chunk=0, failure="rate_limit"))

    events = parse_events(send(chat_client, message_body()).text)

    assert events[-1][0] == "error"
    assert events[-1][1]["category"] == "rate_limited"


def test_the_run_limit_ends_the_run_and_keeps_the_partial_text(
    chat_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run still going at the limit ends with a timeout error, keeping its text (US2 scenario 6, FR-015).

    Input: the limit lowered to 0.3 s; 10 chunks 0.1 s apart.
    """
    monkeypatch.setattr(runs, "RUN_TIME_LIMIT_SECONDS", 0.3)
    use_script(chat_client.app, FakeScript(chunks=[f"w{index} " for index in range(10)], delay_seconds=0.1))

    events = parse_events(send(chat_client, message_body()).text)

    assert events[-1][0] == "error"
    assert events[-1][1]["category"] == "timeout"
    streamed = joined_text(events)
    assert streamed != ""
    assistant = saved_message(chat_client.app.state.settings, uuid.UUID(events[0][1]["assistant_message_id"]))
    assert (assistant.status, assistant.text) == ("error", streamed)


def test_an_unexpected_failure_in_our_code_is_an_internal_error(
    chat_client: TestClient, monkeypatch: pytest.MonkeyPatch, log_lines: LogLines
) -> None:
    """A bug on our side gives internal_error and a logged stack trace with the run and request IDs.

    Input: the incremental text save patched to raise RuntimeError; X-Request-ID: chat-check-2.
    """

    async def broken_save(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(runs, "SAVE_INTERVAL_SECONDS", 0.0)
    monkeypatch.setattr(runs, "save_assistant_text", broken_save)
    use_script(chat_client.app, FakeScript(chunks=["a", "b"]))

    events = parse_events(send(chat_client, message_body(), headers={"X-Request-ID": "chat-check-2"}).text)

    assert events[-1] == (
        "error",
        {"category": "internal_error", "message": INTERNAL_ERROR_MESSAGE, "request_id": "chat-check-2"},
    )
    failures = [line for line in log_lines() if line["message"] == "run failed"]
    assert len(failures) == 1
    assert failures[0]["level"] == "ERROR"
    assert failures[0]["request_id"] == "chat-check-2"
    assert failures[0]["run_id"] == events[0][1]["run_id"]
    assert "RuntimeError: boom" in failures[0]["exception"]


def test_a_database_failure_at_the_end_is_reported_and_the_backend_survives(
    chat_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database failing mid-run gives internal_error; the backend keeps answering (spec edge case).

    Input: the final save patched to raise OSError once; then /healthz and a send on another thread.
    """
    real_finish = runs.finish_assistant_message
    calls: list[int] = []

    async def finish_failing_once(*args: object, **kwargs: object) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise OSError("database went away")
        await real_finish(*args, **kwargs)

    monkeypatch.setattr(runs, "finish_assistant_message", finish_failing_once)
    use_script(chat_client.app, FakeScript(chunks=["a"]))

    events = parse_events(send(chat_client, message_body()).text)

    assert events[-1][0] == "error"
    assert events[-1][1]["category"] == "internal_error"
    assert chat_client.get("/healthz").status_code == 200
    next_events = parse_events(send(chat_client, message_body("Again")).text)
    assert next_events[-1] == ("done", {"status": "complete"})


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"text": "a" * 8001, "client_message_id": str(uuid.uuid4())}, 422),
        ({"text": "   ", "client_message_id": str(uuid.uuid4())}, 422),
        ({"text": "a" * (300 * 1024), "client_message_id": str(uuid.uuid4())}, 413),
    ],
    ids=["8001-characters", "whitespace-only", "over-256-kb"],
)
def test_invalid_requests_are_rejected_and_nothing_is_saved(
    chat_client: TestClient, body: dict[str, str], status: int
) -> None:
    """Rejected before any stream opens, with no rows saved (US2 scenarios 2 and 3, FR-011)."""
    response = chat_client.post(STREAM_PATH, json=body)

    assert response.status_code == status
    assert response.headers["content-type"] == "application/json"
    assert saved_messages(chat_client.app.state.settings) == []


def test_the_model_receives_the_earlier_turns(chat_client: TestClient) -> None:
    """A message to an existing thread sends the system prompt, the earlier turn, then the new text (FR-016).

    Input: "First?" (answer "One."), then "Second?" with the first thread's ID.
    """
    use_script(chat_client.app, FakeScript(chunks=["One."]))
    first = parse_events(send(chat_client, message_body("First?")).text)
    thread_id = uuid.UUID(first[0][1]["thread_id"])

    model = use_script(chat_client.app, FakeScript(chunks=["Two."]))
    second = parse_events(send(chat_client, message_body("Second?", thread_id=thread_id)).text)

    assert second[0][1]["thread_id"] == str(thread_id)
    model_input = model.received_inputs[-1]
    kinds_and_texts = [(message.type, message.text) for message in model_input]
    assert kinds_and_texts[0][0] == "system"
    assert kinds_and_texts[1:] == [("human", "First?"), ("ai", "One."), ("human", "Second?")]


def test_a_fake_model_never_needs_the_network(chat_client: TestClient) -> None:
    """The default app model in tests is the scripted fake (FR-005, SC-009)."""
    assert isinstance(chat_client.app.state.chat_model, FakeChatModel)
