"""Request IDs, security headers, CORS, request logging and the error shape.

Covers FR-006, FR-007, FR-012 to FR-014, FR-016, FR-017. Contracts: http-api.md, log-format.md.
No database is needed: readiness answers 503 because the database is unreachable.
"""

import logging
import re
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from httpx import Response as HttpResponse

from app.main import create_app
from tests.conftest import LogLines, make_settings

ALLOWED_ORIGIN = "http://localhost:8090"
SECURITY_HEADERS = {
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
}
GENERATED_ID = re.compile(r"^[0-9a-f]{32}$")
BODY_LIMIT = 64 * 1024


async def echo(request: Request) -> Response:
    await request.body()
    return Response(status_code=204)


async def boom() -> None:
    raise RuntimeError("boom password=hunter2")


@pytest.fixture
def app() -> FastAPI:
    application = create_app(make_settings(postgres_host="127.0.0.1", postgres_port=1))
    application.add_api_route("/test-echo", echo, methods=["POST"])
    application.add_api_route("/test-boom", boom, methods=["GET"])
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def preflight(client: TestClient, origin: str) -> HttpResponse:
    headers = {"Origin": origin, "Access-Control-Request-Method": "GET"}
    return client.options("/healthz", headers=headers)


def request_lines(log_lines: LogLines, message: str = "request") -> list[dict[str, Any]]:
    return [line for line in log_lines() if line["message"] == message and line["logger"] == "app.request"]


# Request IDs (FR-012)


def test_valid_request_id_is_echoed(client: TestClient, log_lines: LogLines) -> None:
    """A valid incoming ID is echoed and logged. Input: GET /healthz with X-Request-ID: manual-check-1."""
    response = client.get("/healthz", headers={"X-Request-ID": "manual-check-1"})

    assert response.headers["x-request-id"] == "manual-check-1"
    assert request_lines(log_lines)[-1]["request_id"] == "manual-check-1"


@pytest.mark.parametrize("bad_id", ["", "a" * 129, "bad id!"])
def test_invalid_request_id_is_replaced(client: TestClient, bad_id: str) -> None:
    """An invalid ID is replaced by a new 32-character hex ID. Input: X-Request-ID "", 129 x "a", or "bad id!"."""
    response = client.get("/healthz", headers={"X-Request-ID": bad_id})

    assert GENERATED_ID.match(response.headers["x-request-id"])


# Security headers on every response (FR-006)


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/healthz", 200),
        ("GET", "/no-such-page", 404),
        ("POST", "/healthz", 405),
        ("GET", "/test-boom", 500),
        ("GET", "/readyz", 503),
    ],
)
def test_every_response_has_id_and_security_headers(client: TestClient, method: str, path: str, status: int) -> None:
    """200, 404, 405, 500 and 503 all carry the ID and security headers. Input: for example GET /no-such-page."""
    response = client.request(method, path)

    assert response.status_code == status
    assert "x-request-id" in response.headers
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value


def test_preflight_has_id_and_security_headers(client: TestClient) -> None:
    """A CORS preflight carries the ID and security headers. Input: OPTIONS /healthz from http://localhost:8090."""
    response = preflight(client, ALLOWED_ORIGIN)

    assert "x-request-id" in response.headers
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value


# CORS (FR-007)


def test_preflight_from_the_app_origin_is_allowed(client: TestClient) -> None:
    """APP_ORIGIN gets Allow-Origin with credentials. Input: OPTIONS /healthz with Origin: http://localhost:8090."""
    response = preflight(client, ALLOWED_ORIGIN)

    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"


def test_preflight_from_another_origin_is_refused(client: TestClient) -> None:
    """Any other origin gets 400 and no Allow-Origin. Input: OPTIONS /healthz with Origin: http://evil.example."""
    response = preflight(client, "http://evil.example")

    # Allow-Origin is the header that grants access; Starlette's fixed method and header lists grant nothing alone.
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


# Request log line (FR-013, FR-014)


def test_info_request_line_has_sizes_but_no_body(client: TestClient, log_lines: LogLines) -> None:
    """At INFO the request line has sizes but no content. Input: POST /test-echo {"message": "private chat text"}."""
    body = '{"message": "private chat text"}'

    client.post("/test-echo", content=body, headers={"Content-Type": "application/json"})

    [line] = request_lines(log_lines)
    assert line["method"] == "POST"
    assert line["route"] == "/test-echo"
    assert line["status"] == 204
    assert isinstance(line["duration_ms"], float)
    assert line["request_bytes"] == len(body)
    assert line["response_bytes"] == 0
    assert all("private chat text" not in str(captured) for captured in log_lines())
    assert request_lines(log_lines, "request detail") == []


def test_health_checks_are_logged_at_info(client: TestClient, log_lines: LogLines) -> None:
    """Health checks get an INFO request line like any route. Input: GET /healthz."""
    client.get("/healthz")

    [line] = request_lines(log_lines)
    assert line["level"] == "INFO"
    assert line["route"] == "/healthz"
    assert line["status"] == 200


def test_debug_detail_line_masks_secret_headers(client: TestClient, log_lines: LogLines) -> None:
    """The DEBUG detail line masks secret headers and query values. Input: GET /healthz?token=abc, a Bearer header."""
    logging.getLogger().setLevel(logging.DEBUG)

    client.get(
        "/healthz?page=2&token=abc", headers={"Authorization": "Bearer abc123secret", "Cookie": "session=xyz789"}
    )

    [detail] = request_lines(log_lines, "request detail")
    assert detail["level"] == "DEBUG"
    assert detail["request_headers"]["authorization"] == "***"
    assert detail["request_headers"]["cookie"] == "***"
    assert detail["query"] == {"page": "2", "token": "***"}
    assert detail["response_body"] == {"status": "ok"}
    for secret in ("abc123secret", "xyz789"):
        assert all(secret not in str(captured) for captured in log_lines())


def test_debug_detail_line_cuts_large_bodies(client: TestClient, log_lines: LogLines) -> None:
    """The DEBUG detail line keeps only the first 64 KB of a body. Input: POST /test-echo with 70 KB of "x"."""
    logging.getLogger().setLevel(logging.DEBUG)

    client.post("/test-echo", content="x" * (70 * 1024), headers={"Content-Type": "text/plain"})

    [detail] = request_lines(log_lines, "request detail")
    body = detail["request_body"]
    assert body["truncated"] is True
    assert len(body["text"]) == BODY_LIMIT


# Error shape (FR-012, FR-017)


@pytest.mark.parametrize(
    ("method", "path", "code"),
    [("GET", "/no-such-page", "not_found"), ("POST", "/healthz", "method_not_allowed")],
)
def test_not_found_and_method_not_allowed_use_the_error_shape(
    client: TestClient, method: str, path: str, code: str
) -> None:
    """404 and 405 use the error shape with the request ID. Input: GET /no-such-page, POST /healthz."""
    response = client.request(method, path)

    error = response.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == response.headers["x-request-id"]


def test_readiness_failure_carries_the_request_id(client: TestClient) -> None:
    """The 503 body's request_id matches the X-Request-ID header. Input: GET /readyz with no database."""
    response = client.get("/readyz")

    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_unhandled_error_is_logged_and_answered_generically(client: TestClient, log_lines: LogLines) -> None:
    """An exception gives a generic 500 and a masked ERROR line. Input: a route raising "boom password=hunter2"."""
    response = client.get("/test-boom")

    request_id = response.headers["x-request-id"]
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Something went wrong. Please quote the reference if you report it.",
            "request_id": request_id,
        }
    }
    [error_line] = [line for line in log_lines() if line["message"] == "unhandled error"]
    assert error_line["level"] == "ERROR"
    assert error_line["request_id"] == request_id
    assert "RuntimeError" in error_line["exception"]
    assert "hunter2" not in error_line["exception"]
    assert "***" in error_line["exception"]
