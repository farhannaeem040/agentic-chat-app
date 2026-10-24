"""One error shape for every error response (FR-012, FR-017). Contract: contracts/http-api.md."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

GENERIC_MESSAGE = "The request could not be completed."


def error_body(code: str, message: str, fields: list[dict[str, str]] | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message, "request_id": request_id_var.get()}
    if fields is not None:
        error["fields"] = fields
    return {"error": error}


async def http_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise exc
    match exc.status_code:
        case 404:
            code, message = "not_found", "The requested resource was not found."
        case 405:
            code, message = "method_not_allowed", "This method is not allowed here."
        case status:  # matches any other value and names it, like `default` in a C# switch
            code = f"http_{status}"
            message = exc.detail if isinstance(exc.detail, str) else GENERIC_MESSAGE
    return JSONResponse(status_code=exc.status_code, content=error_body(code, message), headers=exc.headers)


async def validation_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    # Only where and what: the submitted value is never echoed back.
    fields = [{"field": ".".join(str(part) for part in item["loc"]), "issue": item["msg"]} for item in exc.errors()]
    return JSONResponse(status_code=422, content=error_body("validation_error", "The request is invalid.", fields))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
