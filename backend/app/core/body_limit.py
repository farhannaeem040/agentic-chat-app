"""The request body limit: 256 KB for every route (002 FR-011, NFR-SEC-011). Rules: research.md R6.

Uvicorn sets no limit, and FastAPI reads the whole body before a route runs, so the limit sits in front of
the app as a small ASGI middleware. It is added innermost in create_app, so its 413 still gets CORS,
X-Request-ID and the security headers from the middleware outside it.
"""

import json

from fastapi import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import TOO_LARGE_CODE, TOO_LARGE_MESSAGE, error_body

MAX_REQUEST_BODY_BYTES = 256 * 1024  # 262,144 bytes


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        """Remember the next app in the chain. Input: the inner ASGI app (here the routes)."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Refuse a request body over MAX_REQUEST_BODY_BYTES with 413 request_too_large; pass everything else on.

        Workflow:
            1. Pass anything that is not HTTP straight through.
            2. If the Content-Length header is over the limit, answer 413 at once, without reading the body.
            3. Otherwise count the body bytes as the app reads them. When the count passes the limit, raise
               HTTPException(413); FastAPI passes it on and the error handler answers request_too_large.
               The route never runs, so nothing is saved.

        Sample request:
            POST /api/v1/chat/stream HTTP/1.1
            Content-Type: application/json
            Content-Length: 307200

        Sample response (413):
            HTTP/1.1 413 Content Too Large
            Content-Type: application/json
            X-Request-ID: 3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b

            {
              "error": {
                "code": "request_too_large",
                "message": "The request is too large.",
                "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
              }
            }
        """
        if scope["type"] != "http":  # for example the lifespan start and stop events
            await self.app(scope, receive, send)
            return

        declared_size = _content_length(scope)  # 307200, or None for a chunked body
        if declared_size is not None and declared_size > MAX_REQUEST_BODY_BYTES:
            await _send_too_large(send)
            return

        received_bytes = 0

        async def receive_with_limit() -> Message:
            """The next request message, after adding its body bytes to the count."""
            nonlocal received_bytes  # assign the variable of the enclosing function, not a new local one
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > MAX_REQUEST_BODY_BYTES:
                    raise HTTPException(status_code=413)  # answered by the error handler as request_too_large
            return message

        await self.app(scope, receive_with_limit, send)


def _content_length(scope: Scope) -> int | None:
    """The Content-Length header as a number, or None when it is missing or not a number."""
    for name, value in scope["headers"]:  # name = b"content-length", value = b"307200"
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:  # a malformed header: let the server and the app deal with it
                return None
    return None


async def _send_too_large(send: Send) -> None:
    """Answer 413 with the shared error body, as JSON."""
    body = json.dumps(error_body(TOO_LARGE_CODE, TOO_LARGE_MESSAGE)).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": 413, "headers": headers})
    await send({"type": "http.response.body", "body": body})
