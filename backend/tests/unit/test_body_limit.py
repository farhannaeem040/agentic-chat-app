"""The 256 KB request body limit (FR-011). Contract: specs/002-model-and-stream/contracts/http-api.md."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.body_limit import MAX_REQUEST_BODY_BYTES, BodySizeLimitMiddleware
from app.core.errors import register_error_handlers
from app.core.middleware import RequestContextMiddleware

route_calls: list[int] = []


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A tiny app with the same middleware order as create_app: request context outside, body limit inside."""
    route_calls.clear()
    app = FastAPI()
    register_error_handlers(app)

    @app.post("/echo-size")
    async def echo_size(request: Request) -> dict[str, int]:
        body = await request.body()
        route_calls.append(len(body))
        return {"bytes": len(body)}

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"status": "ok"}

    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)
    yield TestClient(app)


def assert_too_large(response_status: int, body: dict[str, object], request_id: str | None) -> None:
    assert response_status == 413
    error = body["error"]
    assert isinstance(error, dict)
    assert error["code"] == "request_too_large"
    assert error["message"] == "The request is too large."
    assert error["request_id"] == request_id


def test_limit_is_256_kb() -> None:
    """The limit is 256 KB (NFR-SEC-011)."""
    assert MAX_REQUEST_BODY_BYTES == 256 * 1024


def test_a_body_with_a_large_content_length_is_refused_at_once(client: TestClient) -> None:
    """Content-Length over the limit gets 413 without reading the body or calling the route. Input: 300 KB."""
    response = client.post("/echo-size", content=b"x" * (300 * 1024))

    assert_too_large(response.status_code, response.json(), response.headers.get("x-request-id"))
    assert route_calls == []


def test_a_chunked_body_over_the_limit_is_refused(client: TestClient) -> None:
    """A body without Content-Length is counted as it arrives. Input: 3 chunks of 100 KB, no Content-Length."""

    def chunks() -> Iterator[bytes]:
        for _ in range(3):
            yield b"x" * (100 * 1024)

    response = client.post("/echo-size", content=chunks())

    assert_too_large(response.status_code, response.json(), response.headers.get("x-request-id"))
    assert route_calls == []


def test_a_body_of_exactly_the_limit_passes(client: TestClient) -> None:
    """The limit is inclusive. Input: exactly 262,144 bytes."""
    response = client.post("/echo-size", content=b"x" * MAX_REQUEST_BODY_BYTES)

    assert response.status_code == 200
    assert response.json() == {"bytes": MAX_REQUEST_BODY_BYTES}


def test_requests_without_a_body_are_unaffected(client: TestClient) -> None:
    """GET requests pass straight through. Input: GET /ping."""
    assert client.get("/ping").status_code == 200
