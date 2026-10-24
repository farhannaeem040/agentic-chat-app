"""Validation and HTTP errors use the error shape and never echo input (FR-012). Contract: http-api.md."""

from collections.abc import Iterator

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.main import create_app
from tests.conftest import make_settings


class Payload(BaseModel):
    title: str
    password: str


async def accept(payload: Payload) -> dict[str, str]:
    return {"title": payload.title}


async def bad_request() -> None:
    raise HTTPException(status_code=400, detail="Bad thing")


async def structured_detail() -> None:
    raise HTTPException(status_code=409, detail={"internal": "do not show"})


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(make_settings(postgres_host="127.0.0.1", postgres_port=1))
    app.add_api_route("/test-validate", accept, methods=["POST"])
    app.add_api_route("/test-bad-request", bad_request, methods=["GET"])
    app.add_api_route("/test-conflict", structured_detail, methods=["GET"])
    with TestClient(app) as test_client:
        yield test_client


def test_validation_error_lists_fields_without_values(client: TestClient) -> None:
    """A 422 lists the missing field and never echoes input. Input: POST {"password": "hunter2"} without a title."""
    response = client.post("/test-validate", json={"password": "hunter2"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "The request is invalid."
    assert error["fields"] == [{"field": "body.title", "issue": "Field required"}]
    assert error["request_id"] == response.headers["x-request-id"]
    assert "hunter2" not in response.text


def test_http_exception_with_text_detail(client: TestClient) -> None:
    """A plain-text detail becomes the message, with code http_400. Input: HTTPException(400, detail="Bad thing")."""
    response = client.get("/test-bad-request")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "http_400"
    assert response.json()["error"]["message"] == "Bad thing"


def test_http_exception_with_structured_detail_gets_a_generic_message(client: TestClient) -> None:
    """A non-text detail is hidden behind a generic message. Input: HTTPException(409, detail={"internal": "..."})."""
    response = client.get("/test-conflict")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "http_409"
    assert "do not show" not in response.text
