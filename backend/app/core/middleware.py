"""What happens to every request, in one place (research.md R6).

Request ID in and out, security headers, the request log line (and DEBUG detail),
and turning an unhandled exception into a logged 500 with the generic error body.
"""

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_body
from app.core.logging import request_id_var
from app.core.masking import mask_query

REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,128}")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
BODY_LOG_LIMIT = 64 * 1024
INTERNAL_ERROR_MESSAGE = "Something went wrong. Please quote the reference if you report it."

logger = logging.getLogger("app.request")


@dataclass
class BodySample:
    """Up to BODY_LOG_LIMIT bytes of a body, kept only at DEBUG."""

    data: bytearray = field(default_factory=bytearray)
    truncated: bool = False

    def add(self, chunk: bytes) -> None:
        room = BODY_LOG_LIMIT - len(self.data)
        self.data.extend(chunk[:room])
        if len(chunk) > room:
            self.truncated = True

    def for_log(self) -> object:
        text = self.data.decode("utf-8", errors="replace")
        if self.truncated:
            return {"text": text, "truncated": True}
        if not text:
            return None
        try:
            return json.loads(text)
        except ValueError:
            return text


@dataclass
class Exchange:
    """What the middleware learns about one request while it runs."""

    keep_bodies: bool
    status: int = 0
    response_started: bool = False
    request_bytes: int = 0
    response_bytes: int = 0
    response_headers: dict[str, str] = field(default_factory=dict)
    request_body: BodySample = field(default_factory=BodySample)
    response_body: BodySample = field(default_factory=BodySample)


# Like ASP.NET Core middleware: receives the request, calls the next app, acts on the way back.
class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = pick_request_id(scope)
        token = request_id_var.set(request_id)
        exchange = Exchange(keep_bodies=logger.isEnabledFor(logging.DEBUG))
        started = time.perf_counter()

        async def receive_and_count() -> Message:
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                exchange.request_bytes += len(chunk)
                if exchange.keep_bodies:
                    exchange.request_body.add(chunk)
            return message

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
                exchange.status = message["status"]
                exchange.response_started = True
                exchange.response_headers = dict(headers.items())
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                exchange.response_bytes += len(chunk)
                if exchange.keep_bodies:
                    exchange.response_body.add(chunk)
            await send(message)

        try:
            await self.app(scope, receive_and_count, send_with_headers)
        except Exception:
            logger.error("unhandled error", exc_info=True)
            if exchange.response_started:
                raise  # too late for an error response; the server closes the connection
            await send_internal_error(send_with_headers)
        finally:
            log_request(scope, exchange, started)
            request_id_var.reset(token)


def pick_request_id(scope: Scope) -> str:
    for name, value in scope["headers"]:
        if name == b"x-request-id":
            incoming: str = value.decode("latin-1")  # ASGI headers are untyped bytes pairs
            if REQUEST_ID_PATTERN.fullmatch(incoming):
                return incoming
    return uuid.uuid4().hex


async def send_internal_error(send: Send) -> None:
    body = json.dumps(error_body("internal_error", INTERNAL_ERROR_MESSAGE)).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": 500, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def log_request(scope: Scope, exchange: Exchange, started: float) -> None:
    route = getattr(scope.get("route"), "path", None) or scope["path"]  # the route template when one matched
    summary: dict[str, Any] = {
        "method": scope["method"],
        "route": route,
        "status": exchange.status,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "request_bytes": exchange.request_bytes,
        "response_bytes": exchange.response_bytes,
    }
    logger.info("request", extra={"data": summary})

    if not exchange.keep_bodies:
        return
    # Masked by the log formatter, like every other line.
    detail = {
        "query": mask_query(scope["query_string"].decode("latin-1")),
        "request_headers": {name.decode("latin-1"): value.decode("latin-1") for name, value in scope["headers"]},
        "response_headers": exchange.response_headers,
        "request_body": exchange.request_body.for_log(),
        "response_body": exchange.response_body.for_log(),
    }
    logger.debug("request detail", extra={"data": detail})
