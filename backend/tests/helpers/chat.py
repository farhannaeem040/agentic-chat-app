"""Shared helpers for the chat tests: send a message, read the events, read the saved rows (002)."""

import json
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.dependencies import get_chat_model
from app.core.config import Settings
from app.db.models import Message, Thread
from app.llm.fake import FakeChatModel, FakeScript

STREAM_PATH = "/api/v1/chat/stream"


@dataclass
class SavedMessage:
    """One saved message, read back with a plain synchronous session."""

    id: uuid.UUID
    thread_id: uuid.UUID
    role: str
    text: str
    status: str
    client_message_id: uuid.UUID | None
    model: str | None
    prompt_version: str | None


def use_script(app: FastAPI, script: FakeScript) -> FakeChatModel:
    """Make the app stream from a fake model with this script; returns the model so tests can inspect it."""
    model = FakeChatModel(script=script)
    app.dependency_overrides[get_chat_model] = lambda: model
    return model


def use_model(app: FastAPI, model: FakeChatModel) -> FakeChatModel:
    """Make the app stream from this (possibly customised) fake model."""
    app.dependency_overrides[get_chat_model] = lambda: model
    return model


def message_body(
    text: str = "Hello", thread_id: uuid.UUID | None = None, client_message_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """A valid request body with a new client message ID unless one is given."""
    body: dict[str, Any] = {"text": text, "client_message_id": str(client_message_id or uuid.uuid4())}
    if thread_id is not None:
        body["thread_id"] = str(thread_id)
    return body


def send(client: TestClient, body: dict[str, Any], headers: dict[str, str] | None = None) -> Response:
    """POST one message and wait for the whole stream (TestClient collects the body before it returns)."""
    return client.post(STREAM_PATH, json=body, headers=headers or {})


def parse_events(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Split a text/event-stream body into (event name, data) pairs, in order."""
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        if block.strip() == "":
            continue
        name = ""
        data: dict[str, Any] = {}
        for line in block.split("\n"):
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
        events.append((name, data))
    return events


def event_names(events: list[tuple[str, dict[str, Any]]]) -> list[str]:
    return [name for name, _ in events]


def joined_text(events: list[tuple[str, dict[str, Any]]]) -> str:
    """The answer the client saw: every text_delta joined in order."""
    parts: list[str] = []
    for name, data in events:
        if name == "text_delta":
            parts.append(data["text"])
    return "".join(parts)


def saved_messages(settings: Settings) -> list[SavedMessage]:
    """Every saved message in insert order."""
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        rows = session.scalars(select(Message).order_by(Message.seq)).all()
        result = [
            SavedMessage(
                id=row.id,
                thread_id=row.thread_id,
                role=row.role,
                text=row.text,
                status=row.status,
                client_message_id=row.client_message_id,
                model=row.model,
                prompt_version=row.prompt_version,
            )
            for row in rows
        ]
    engine.dispose()
    return result


def saved_message(settings: Settings, message_id: uuid.UUID) -> SavedMessage:
    """One saved message by ID."""
    for message in saved_messages(settings):
        if message.id == message_id:
            return message
    raise AssertionError(f"message {message_id} was not saved")


def count_threads(settings: Settings) -> int:
    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    with Session(engine) as session:
        count = session.scalar(select(func.count()).select_from(Thread)) or 0
    engine.dispose()
    return count
