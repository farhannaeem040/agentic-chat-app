"""One error shape for every error response (FR-012, FR-017). Contract: contracts/http-api.md."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

GENERIC_MESSAGE = "The request could not be completed."


def error_body(code: str, message: str, fields: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Build the error body that every 4xx and 5xx response uses.

    Inputs: a machine code, a message for people, and for 422 only the list of fields that were wrong.
    Output: the body, with the current request's ID filled in. For example
    error_body("not_found", "The requested resource was not found.") returns
    {"error": {"code": "not_found", "message": "The requested resource was not found.",
    "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"}}.
    """
    # error = {"code": "not_found", "message": "The requested ...", "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"}
    error: dict[str, Any] = {"code": code, "message": message, "request_id": request_id_var.get()}
    if fields is not None:  # only a 422 passes fields
        error["fields"] = fields  # error["fields"] = [{"field": "body.title", "issue": "Field required"}]
    return {"error": error}  # {"error": {"code": "not_found", ...}}


async def http_error(request: Request, exc: Exception) -> JSONResponse:
    """Turn an HTTPException (404, 405, or one raised by a route) into the error shape.

    Workflow:
        1. Hand back anything that is not an HTTPException; FastAPI only routes HTTPExceptions here.
        2. Pick the code and message from the status: 404 and 405 have fixed texts, any other status becomes
           http_<status> with the exception's text, or a generic message if the detail is not plain text.
        3. Answer with the same status, the error body and any headers the exception carried.

    Sample request:
        GET /no-such-page HTTP/1.1
        Host: localhost:8090

    Sample response (404):
        HTTP/1.1 404 Not Found
        Content-Type: application/json
        X-Request-ID: 3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b

        {
          "error": {
            "code": "not_found",
            "message": "The requested resource was not found.",
            "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
          }
        }

    Sample response (405, for POST /healthz):
        {"error": {"code": "method_not_allowed", "message": "This method is not allowed here.", "request_id": "..."}}

    Sample response (400, for raise HTTPException(400, detail="Bad thing")):
        {"error": {"code": "http_400", "message": "Bad thing", "request_id": "..."}}
    """
    if not isinstance(exc, StarletteHTTPException):  # exc = HTTPException(status_code=404, detail="Not Found")
        raise exc  # not ours to answer: let the next handler (or the middleware's 500) deal with it
    match exc.status_code:  # exc.status_code = 404
        case 404:
            code, message = "not_found", "The requested resource was not found."
        case 405:
            code, message = "method_not_allowed", "This method is not allowed here."
        case status:  # matches any other value and names it, like `default` in a C# switch
            code = f"http_{status}"  # code = "http_400"
            # message = "Bad thing" for detail="Bad thing"; GENERIC_MESSAGE for detail={"internal": "..."}
            message = exc.detail if isinstance(exc.detail, str) else GENERIC_MESSAGE
    # JSONResponse(404, {"error": {"code": "not_found", ...}}); exc.headers is usually None
    return JSONResponse(status_code=exc.status_code, content=error_body(code, message), headers=exc.headers)


async def validation_error(request: Request, exc: Exception) -> JSONResponse:
    """Turn a request that fails validation into a 422 that says where and what, never the value sent.

    Workflow:
        1. Hand back anything that is not a RequestValidationError; FastAPI only routes those here.
        2. Build one {"field", "issue"} pair per problem from Pydantic's error list, leaving out the input value.
        3. Answer 422 with the error body and the field list.

    Sample request (a route whose body model needs title and password; title is missing, the password is
    never echoed):
        POST /api/v1/example HTTP/1.1
        Content-Type: application/json

        { "password": "example-only" }

    Sample response (422):
        HTTP/1.1 422 Unprocessable Entity
        Content-Type: application/json

        {
          "error": {
            "code": "validation_error",
            "message": "The request is invalid.",
            "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b",
            "fields": [{ "field": "body.title", "issue": "Field required" }]
          }
        }
    """
    if not isinstance(exc, RequestValidationError):  # exc = RequestValidationError([...])
        raise exc  # not ours to answer
    # Only where and what: the submitted value is never echoed back.
    # exc.errors() = [{"loc": ("body", "title"), "msg": "Field required", "input": {...}}]
    # fields = [{"field": "body.title", "issue": "Field required"}]
    fields = [{"field": ".".join(str(part) for part in item["loc"]), "issue": item["msg"]} for item in exc.errors()]
    # JSONResponse(422, {"error": {"code": "validation_error", ..., "fields": [...]}})
    return JSONResponse(status_code=422, content=error_body("validation_error", "The request is invalid.", fields))


def register_error_handlers(app: FastAPI) -> None:
    """Wire the two handlers above into the app, so every error uses one shape.

    Input: the FastAPI app being built in create_app. Output: none; afterwards a 404, for example, answers with
    {"error": {"code": "not_found", ...}} instead of FastAPI's default {"detail": "Not Found"}.
    """
    app.add_exception_handler(StarletteHTTPException, http_error)  # 404, 405 and any raised HTTPException
    app.add_exception_handler(RequestValidationError, validation_error)  # bad body, query or path values -> 422
