"""Drive the app over raw ASGI, so tests see each event as it is sent (002 research R12).

TestClient and httpx's ASGI transport collect the whole body before they return, so they cannot test
stop, disconnect or timing. This helper calls the ASGI app directly: it hands the request body over,
collects each body chunk as the app sends it, splits the chunks into Server-Sent Events, and can tell
the app that the client has gone away.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI
from starlette.types import Message

from app.core.config import Settings
from app.main import create_app


@dataclass
class StreamEvent:
    """One event as the client received it: event name, parsed JSON data, and when it arrived."""

    name: str
    data: dict[str, Any]
    received_at: float  # time.perf_counter() when the chunk holding it arrived


@dataclass
class AsgiStream:
    """A request in progress: its status, headers and events, and a way to disconnect."""

    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    body: bytearray = field(default_factory=bytearray)
    events: "asyncio.Queue[StreamEvent | None]" = field(default_factory=asyncio.Queue)  # None marks the end
    started: asyncio.Event = field(default_factory=asyncio.Event)
    disconnected: asyncio.Event = field(default_factory=asyncio.Event)
    task: "asyncio.Task[None] | None" = None
    _pending_text: str = ""

    async def next_event(self, timeout: float = 5.0) -> StreamEvent | None:
        """The next event, or None once the stream has ended. Raises TimeoutError if nothing comes in time."""
        return await asyncio.wait_for(self.events.get(), timeout=timeout)

    async def all_events(self, timeout: float = 10.0) -> list[StreamEvent]:
        """Every remaining event until the stream ends."""
        collected: list[StreamEvent] = []
        while True:
            event = await self.next_event(timeout)
            if event is None:
                return collected
            collected.append(event)

    async def disconnect(self) -> None:
        """Act like the client closing the connection: the next receive() says http.disconnect."""
        self.disconnected.set()
        await asyncio.sleep(0)  # let the app notice

    async def close(self, timeout: float = 5.0) -> None:
        """Disconnect if still open, then wait for the app to finish handling the request."""
        self.disconnected.set()
        if self.task is not None:
            await asyncio.wait_for(self.task, timeout=timeout)

    def json(self) -> Any:
        """The body as JSON, for a response that is not a stream (for example a 409)."""
        return json.loads(bytes(self.body))

    def _add_chunk(self, chunk: bytes) -> None:
        """Split the text received so far into complete events ("event: x\\ndata: {...}\\n\\n")."""
        arrived = time.perf_counter()
        self._pending_text += chunk.decode("utf-8")
        while "\n\n" in self._pending_text:
            block, self._pending_text = self._pending_text.split("\n\n", 1)
            name = ""
            data: dict[str, Any] = {}
            for line in block.split("\n"):
                if line.startswith("event: "):
                    name = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    data = json.loads(line.removeprefix("data: "))
            if name:
                self.events.put_nowait(StreamEvent(name=name, data=data, received_at=arrived))


async def open_stream(
    app: FastAPI,
    path: str,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    spec_version: str = "2.3",
    method: str = "POST",
) -> AsgiStream:
    """Start one request against the app and return as soon as the response has started.

    spec_version "2.3" is what Uvicorn 0.54 reports: Starlette then listens for http.disconnect while
    streaming. "2.4" makes Starlette rely on the server instead, which tests the app's own disconnect guard.
    """
    body = json.dumps(json_body).encode() if json_body is not None else b""
    raw_headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    for name, value in (headers or {}).items():
        raw_headers.append((name.lower().encode("latin-1"), value.encode("latin-1")))
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": spec_version},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    stream = AsgiStream()
    body_sent = False

    async def receive() -> Message:
        nonlocal body_sent
        if not body_sent:  # the first call gets the whole request body
            body_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await stream.disconnected.wait()  # later calls wait until the test disconnects
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            stream.status = message["status"]
            stream.headers = {name.decode("latin-1"): value.decode("latin-1") for name, value in message["headers"]}
            stream.started.set()
        elif message["type"] == "http.response.body":
            chunk = message.get("body", b"")
            stream.body.extend(chunk)
            stream._add_chunk(chunk)
            if not message.get("more_body", False):
                stream.events.put_nowait(None)  # the response is complete

    async def run_app() -> None:
        try:
            await app(scope, receive, send)
        finally:
            stream.events.put_nowait(None)  # wake anyone waiting, even if the app ended without a body

    stream.task = asyncio.create_task(run_app())
    await asyncio.wait_for(stream.started.wait(), timeout=5.0)
    return stream


@asynccontextmanager
async def lifespan_app(settings: Settings) -> AsyncIterator[FastAPI]:
    """create_app(settings) with its lifespan running (engine and chat model), like `with TestClient(...)`."""
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        yield app
