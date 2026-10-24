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
        """Keep as much of one body chunk as still fits under the limit.

        Input: the next chunk, for example b'{"title": "x"}'. Output: none; data grows by up to that many bytes,
        and truncated becomes True once a chunk did not fit, for example after 70 KB of b"x".
        """
        room = BODY_LOG_LIMIT - len(self.data)  # room = 65536 - 0 = 65536 on the first chunk
        self.data.extend(chunk[:room])  # keeps chunk[:65536]; the rest is dropped
        if len(chunk) > room:  # a 71680-byte chunk with room 65536
            self.truncated = True  # truncated = True: for_log() will say so

    def for_log(self) -> object:
        """The kept body in the most readable form for the log line.

        Output: None for an empty body, the parsed JSON when it is JSON (for example {"status": "ok"}),
        the plain text otherwise (for example "hello"), or {"text": "xxx...", "truncated": True} when cut.
        """
        text = self.data.decode("utf-8", errors="replace")  # text = '{"status": "ok"}'; bad bytes become U+FFFD
        if self.truncated:  # the body was longer than BODY_LOG_LIMIT
            return {"text": text, "truncated": True}  # {"text": "xxxx...", "truncated": True}
        if not text:  # an empty body, as for a GET
            return None
        try:
            return json.loads(text)  # {"status": "ok"}
        except ValueError:  # not JSON, for example "hello"
            return text  # "hello"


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
        """Remember the next app in the chain. Input: the inner ASGI app (here the CORS middleware)."""
        self.app = app  # self.app = CORSMiddleware(...)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run one request through the app and wrap it with the request ID, headers, logging and the 500 answer.

        Workflow:
            1. Pass anything that is not HTTP (for example the lifespan start and stop events) straight through.
            2. Pick the request ID: the incoming X-Request-ID if valid, otherwise a new 32-character hex ID,
               and store it in request_id_var so every log line and error body of this request carries it.
            3. Call the app with wrapped receive and send: receive counts the request bytes (and keeps the body
               at DEBUG); send adds X-Request-ID and the security headers and records status and response size.
            4. If the app raises, log "unhandled error" with the traceback and answer 500 with the generic
               error body, unless the response had already started (then the connection is closed instead).
            5. Always: write the "request" log line (and "request detail" at DEBUG), then clear the request ID.

        Sample request:
            GET /healthz HTTP/1.1
            Host: localhost:8090
            X-Request-ID: manual-check-1

        Sample response (headers this middleware adds to every response):
            HTTP/1.1 200 OK
            X-Request-ID: manual-check-1
            Content-Security-Policy: default-src 'none'; frame-ancestors 'none'
            X-Content-Type-Options: nosniff
            Referrer-Policy: no-referrer

            { "status": "ok" }

        Sample response (500, when a route raises RuntimeError):
            HTTP/1.1 500 Internal Server Error
            Content-Type: application/json
            X-Request-ID: 3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b

            {
              "error": {
                "code": "internal_error",
                "message": "Something went wrong. Please quote the reference if you report it.",
                "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
              }
            }
        """
        if scope["type"] != "http":  # scope["type"] = "lifespan" at startup and shutdown
            await self.app(scope, receive, send)  # not a request: nothing to add
            return

        request_id = pick_request_id(scope)  # request_id = "manual-check-1", or "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
        token = request_id_var.set(request_id)  # from now on request_id_var.get() = "manual-check-1"
        exchange = Exchange(keep_bodies=logger.isEnabledFor(logging.DEBUG))  # keep_bodies = False at INFO
        started = time.perf_counter()  # started = 1234.5678 (seconds on a monotonic clock)

        async def receive_and_count() -> Message:
            """Read the next request message for the app, counting its body bytes on the way.

            Output: the message unchanged, for example {"type": "http.request", "body": b'{"title": "x"}'}.
            """
            message = await receive()  # message = {"type": "http.request", "body": b'{"title": "x"}', ...}
            if message["type"] == "http.request":  # a body chunk, not "http.disconnect"
                chunk = message.get("body", b"")  # chunk = b'{"title": "x"}'
                exchange.request_bytes += len(chunk)  # request_bytes = 14
                if exchange.keep_bodies:  # only at DEBUG
                    exchange.request_body.add(chunk)  # keeps b'{"title": "x"}' for the detail line
            return message

        async def send_with_headers(message: Message) -> None:
            """Send the app's next response message, adding headers to the start and counting the body.

            Input: for example {"type": "http.response.start", "status": 200, "headers": [...]}.
            Output: none; the message goes to the client with X-Request-ID and the security headers added.
            """
            if message["type"] == "http.response.start":  # the status line and headers
                headers = MutableHeaders(scope=message)  # edits message["headers"] in place
                headers["X-Request-ID"] = request_id  # X-Request-ID: manual-check-1
                for name, value in SECURITY_HEADERS.items():  # name = "X-Content-Type-Options", value = "nosniff"
                    headers[name] = value  # X-Content-Type-Options: nosniff
                exchange.status = message["status"]  # status = 200
                exchange.response_started = True  # too late for a 500 from here on
                # response_headers = {"content-type": "application/json", "x-request-id": "manual-check-1", ...}
                exchange.response_headers = dict(headers.items())
            elif message["type"] == "http.response.body":  # a body chunk
                chunk = message.get("body", b"")  # chunk = b'{"status":"ok"}'
                exchange.response_bytes += len(chunk)  # response_bytes = 15
                if exchange.keep_bodies:  # only at DEBUG
                    exchange.response_body.add(chunk)  # keeps b'{"status":"ok"}' for the detail line
            await send(message)  # on to the client

        try:
            await self.app(scope, receive_and_count, send_with_headers)  # run CORS, routing and the route itself
        except Exception:  # for example RuntimeError("boom") from a route
            logger.error("unhandled error", exc_info=True)  # one ERROR line with the masked traceback
            if exchange.response_started:  # headers already sent: a 500 can no longer be sent
                raise  # too late for an error response; the server closes the connection
            await send_internal_error(send_with_headers)  # 500 {"error": {"code": "internal_error", ...}}
        finally:
            log_request(scope, exchange, started)  # {"message": "request", "route": "/healthz", "status": 200, ...}
            request_id_var.reset(token)  # request_id_var.get() = None again


def pick_request_id(scope: Scope) -> str:
    """The incoming X-Request-ID if it is safe to reuse, otherwise a new random ID.

    Input: the request scope. Output: for example "manual-check-1" for X-Request-ID: manual-check-1,
    or a new "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b" when the header is missing, empty, too long or "bad id!".
    """
    for name, value in scope["headers"]:  # name = b"x-request-id", value = b"manual-check-1"
        if name == b"x-request-id":  # ASGI header names arrive lower case
            incoming: str = value.decode("latin-1")  # ASGI headers are untyped bytes pairs
            if REQUEST_ID_PATTERN.fullmatch(incoming):  # 1 to 128 of A-Z a-z 0-9 . _ -
                return incoming  # "manual-check-1"
    return uuid.uuid4().hex  # "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"


async def send_internal_error(send: Send) -> None:
    """Answer 500 with the generic error body, for an exception no handler caught.

    Workflow:
        1. Build the error body with code internal_error and the current request ID.
        2. Send the response start (status 500, JSON content type and length), then the body.

    Sample request:
        GET /api/v1/example HTTP/1.1   (a route that raises RuntimeError("boom"))

    Sample response (500):
        HTTP/1.1 500 Internal Server Error
        Content-Type: application/json
        X-Request-ID: 3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b

        {
          "error": {
            "code": "internal_error",
            "message": "Something went wrong. Please quote the reference if you report it.",
            "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
          }
        }
    """
    # body = b'{"error": {"code": "internal_error", "message": "Something went wrong...", "request_id": "3f2a..."}}'
    body = json.dumps(error_body("internal_error", INTERNAL_ERROR_MESSAGE)).encode()
    # headers = [(b"content-type", b"application/json"), (b"content-length", b"146")]
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": 500, "headers": headers})  # status line and headers
    await send({"type": "http.response.body", "body": body})  # the JSON body


def log_request(scope: Scope, exchange: Exchange, started: float) -> None:
    """Write the request summary line, and at DEBUG the detail line with headers and bodies.

    Inputs: the request scope, what the middleware recorded, and the start time.
    Output: none. At INFO, one line such as {"message": "request", "method": "GET", "route": "/healthz",
    "status": 200, "duration_ms": 1.4, "request_bytes": 0, "response_bytes": 15}. No body text at INFO.
    """
    route = getattr(scope.get("route"), "path", None) or scope["path"]  # the route template when one matched
    # summary = {"method": "GET", "route": "/healthz", "status": 200, "duration_ms": 1.4, ...}
    summary: dict[str, Any] = {
        "method": scope["method"],
        "route": route,
        "status": exchange.status,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "request_bytes": exchange.request_bytes,
        "response_bytes": exchange.response_bytes,
    }
    logger.info("request", extra={"data": summary})  # the INFO line; the formatter merges summary into it

    if not exchange.keep_bodies:  # at INFO and above: stop here, no content is logged
        return
    # Masked by the log formatter, like every other line.
    # detail = {"query": {"page": "2", "token": "***"}, "request_headers": {"authorization": "Bearer x"}, ...}
    detail = {
        "query": mask_query(scope["query_string"].decode("latin-1")),
        "request_headers": {name.decode("latin-1"): value.decode("latin-1") for name, value in scope["headers"]},
        "response_headers": exchange.response_headers,
        "request_body": exchange.request_body.for_log(),
        "response_body": exchange.response_body.for_log(),
    }
    logger.debug("request detail", extra={"data": detail})  # the DEBUG line; authorization becomes "***" here
