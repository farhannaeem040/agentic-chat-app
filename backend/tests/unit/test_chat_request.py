"""The chat request body and its limits (FR-011, FR-012). Contract: specs/002-model-and-stream/contracts/http-api.md."""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import chat
from app.api.chat import MAX_MESSAGE_CHARACTERS, ChatStreamRequest
from app.api.dependencies import get_chat_model, get_model_config
from app.llm.config import MODELS_FILE, load_model_config
from app.llm.fake import FakeChatModel
from app.main import create_app
from tests.conftest import make_settings


def request_with(text: str, **extra: Any) -> ChatStreamRequest:
    return ChatStreamRequest.model_validate({"text": text, "client_message_id": str(uuid.uuid4()), **extra})


def test_exactly_8000_characters_are_accepted() -> None:
    """The limit is inclusive (spec edge case). Input: 8,000 times "a"."""
    assert MAX_MESSAGE_CHARACTERS == 8000
    assert len(request_with("a" * 8000).text) == 8000


def test_8001_characters_are_rejected() -> None:
    """One character over the limit is rejected (FR-011). Input: 8,001 times "a"."""
    with pytest.raises(ValidationError):
        request_with("a" * 8001)


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_empty_or_whitespace_only_text_is_rejected(text: str) -> None:
    """Text must contain a character that is not whitespace (FR-011). Input: "", "   ", a tab and a newline."""
    with pytest.raises(ValidationError):
        request_with(text)


def test_text_is_kept_exactly_as_sent() -> None:
    """Text is not trimmed (FR-011). Input: "  hi  "."""
    assert request_with("  hi  ").text == "  hi  "


def test_characters_are_counted_as_code_points() -> None:
    """A single emoji is one character; an emoji built from several code points counts as several (FR-011).

    Input: 8,000 single emoji (accepted); a family emoji of 5 code points repeated 1,601 times (rejected).
    """
    assert len(request_with("😀" * 8000).text) == 8000
    family = "👨‍👩‍👧"  # man, zero-width joiner, woman, zero-width joiner, girl: 5 code points
    assert len(family) == 5
    with pytest.raises(ValidationError):
        request_with(family * 1601)


@pytest.mark.parametrize("client_message_id", [None, "not-a-uuid", ""])
def test_client_message_id_must_be_a_uuid(client_message_id: str | None) -> None:
    """client_message_id is required and must be a UUID (US3 scenario 5). Input: missing, "not-a-uuid", ""."""
    body: dict[str, Any] = {"text": "Hi"}
    if client_message_id is not None:
        body["client_message_id"] = client_message_id

    with pytest.raises(ValidationError):
        ChatStreamRequest.model_validate(body)


def test_thread_id_is_optional() -> None:
    """thread_id may be absent or null; a new thread is started then. Input: no thread_id, and thread_id=None."""
    assert request_with("Hi").thread_id is None
    assert request_with("Hi", thread_id=None).thread_id is None


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The app with no database and no lifespan: validation fails before anything would be saved."""
    settings = make_settings(postgres_host="127.0.0.1", postgres_port=1)
    app = create_app(settings)
    app.dependency_overrides[get_chat_model] = lambda: FakeChatModel()
    app.dependency_overrides[get_model_config] = lambda: load_model_config(settings, MODELS_FILE)

    async def must_not_be_called(*args: object, **kwargs: object) -> None:
        pytest.fail("start_chat must not run for an invalid request")

    monkeypatch.setattr(chat, "start_chat", must_not_be_called)
    yield TestClient(app)  # without `with`: the lifespan (database engine, chat model) does not start


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"text": "a" * 8001, "client_message_id": str(uuid.uuid4())}, "body.text"),
        ({"text": "   ", "client_message_id": str(uuid.uuid4())}, "body.text"),
        ({"text": "Hi"}, "body.client_message_id"),
        ({"text": "Hi", "client_message_id": "not-a-uuid"}, "body.client_message_id"),
    ],
    ids=["too-long", "whitespace", "no-client-id", "bad-client-id"],
)
def test_invalid_request_is_a_422_without_the_text(client: TestClient, body: dict[str, Any], field: str) -> None:
    """Each rejection uses the shared 422 shape, names the field, and never echoes the text (FR-012)."""
    response = client.post("/api/v1/chat/stream", json=body)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert field in [item["field"] for item in error["fields"]]
    assert "aaaa" not in response.text
