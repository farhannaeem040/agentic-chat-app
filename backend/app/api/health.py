"""Liveness and readiness checks (FR-003 to FR-005). Contract: contracts/http-api.md."""

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.logging import request_id_var

# The one allowed api -> db call (plan, Layer Rules): a readiness ping has no business rule.
from app.db.session import ping_database

router = APIRouter()


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Alive whenever the process can answer. Never touches the database (FR-003).

    Also served at GET /api/v1/healthz (see create_app).

    Workflow:
        1. Return the fixed body {"status": "ok"}. Nothing is checked: answering at all proves the process is alive.
        2. The request middleware adds X-Request-ID and the security headers on the way out.

    Returns:
        200 OK: always, from this function. It never returns 503, even when the database is down.
        405 Method Not Allowed: any method but GET, answered by FastAPI with the error body before this runs.
        500 Internal Server Error: only if something outside this function fails; the middleware answers it.

    Sample request:
        GET /healthz HTTP/1.1
        Host: localhost:8090
        X-Request-ID: manual-check-1

    Sample response (200):
        HTTP/1.1 200 OK
        Content-Type: application/json
        X-Request-ID: manual-check-1

        { "status": "ok" }

    Sample response (503):
        None. Liveness has no 503 case; use /readyz to see whether the database answers.
    """
    return {"status": "ok"}


@router.get("/readyz", response_model=None)
async def readyz() -> dict[str, Any] | JSONResponse:
    """Ready only when the database answers (FR-004, FR-005).

    Also served at GET /api/v1/readyz (see create_app).

    Workflow:
        1. Ask the database for SELECT 1 through ping_database(), which gives up after 2 seconds.
        2. If it answered, return 200 with the ready body.
        3. If it did not (down, too slow, or the engine is not started), return 503 with the not-ready body and
           the request ID, so the failure can be found in the logs.
        4. The request middleware adds X-Request-ID and the security headers on the way out.

    Returns:
        200 OK: the database answered within 2 seconds.
        503 Service Unavailable: the database did not answer within 2 seconds.
        405 Method Not Allowed: any method but GET, answered by FastAPI with the error body before this runs.
        500 Internal Server Error: only if something outside this function fails; the middleware answers it.

    Sample request:
        GET /readyz HTTP/1.1
        Host: localhost:8090
        X-Request-ID: manual-check-1

    Sample response (200):
        HTTP/1.1 200 OK
        Content-Type: application/json
        X-Request-ID: manual-check-1

        { "status": "ready", "checks": { "database": "ok" } }

    Sample response (503):
        HTTP/1.1 503 Service Unavailable
        Content-Type: application/json
        X-Request-ID: 3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b

        {
          "status": "not_ready",
          "checks": { "database": "unreachable" },
          "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
        }
    """
    if await ping_database():
        return {"status": "ready", "checks": {"database": "ok"}}
    body = {"status": "not_ready", "checks": {"database": "unreachable"}, "request_id": request_id_var.get()}
    return JSONResponse(status_code=503, content=body)
