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
    """Alive whenever the process can answer. Never touches the database."""
    return {"status": "ok"}


@router.get("/readyz", response_model=None)
async def readyz() -> dict[str, Any] | JSONResponse:
    """Ready only when the database answers."""
    if await ping_database():
        return {"status": "ready", "checks": {"database": "ok"}}
    body = {"status": "not_ready", "checks": {"database": "unreachable"}, "request_id": request_id_var.get()}
    return JSONResponse(status_code=503, content=body)
