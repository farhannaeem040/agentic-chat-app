"""Validation and HTTP errors use the error shape and never echo input (001 FR-012; 002 FR-012, FR-020).

Contracts: 001 and 002 http-api.md.
"""

from collections.abc import Iterator

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.errors import ApiError, error_body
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


RUN_ACTIVE_MESSAGE = "A reply is already running in this thread. Wait for it to finish or stop it."
DUPLICATE_DETAILS = {"thread_id": "a1b2c3d4-0000-4000-8000-000000000000", "user_message_id": "e5f6-0000"}


async def run_active() -> None:
    raise ApiError(409, "run_active", RUN_ACTIVE_MESSAGE)


async def duplicate() -> None:
    raise ApiError(409, "duplicate_message", "This message was already sent.", details=DUPLICATE_DETAILS)


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(make_settings(postgres_host="127.0.0.1", postgres_port=1))
    app.add_api_route("/test-validate", accept, methods=["POST"])
    app.add_api_route("/test-bad-request", bad_request, methods=["GET"])
    app.add_api_route("/test-conflict", structured_detail, methods=["GET"])
    app.add_api_route("/test-run-active", run_active, methods=["GET"])
    app.add_api_route("/test-duplicate", duplicate, methods=["GET"])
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


def test_api_error_uses_the_error_shape_without_details(client: TestClient) -> None:
    """ApiError answers with its status, code and message, and no details key. Input: ApiError(409, "run_active")."""
    response = client.get("/test-run-active")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "run_active",
            "message": RUN_ACTIVE_MESSAGE,
            "request_id": response.headers["x-request-id"],
        }
    }


def test_api_error_with_details_adds_them(client: TestClient) -> None:
    """details appear under error.details, exactly as given. Input: ApiError(409, "duplicate_message", details=...)."""
    response = client.get("/test-duplicate")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "duplicate_message"
    assert error["details"] == DUPLICATE_DETAILS


def test_error_body_without_details_is_unchanged() -> None:
    """error_body() without details has exactly code, message and request_id. Input: error_body("not_found", "x")."""
    body = error_body("not_found", "x")

    assert set(body["error"]) == {"code", "message", "request_id"}
