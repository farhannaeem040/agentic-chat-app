# Contract: Stream Events

The body of a successful `POST /api/v1/chat/stream` ([http-api.md](http-api.md)). This file fixes the event payloads that architecture.md section 4 left open, and it replaces the "003" reference in architecture.md section 11. FE-04 and FE-05 build on it.

## Wire format

Server-Sent Events (`text/event-stream`, UTF-8). Each event is an `event:` line, a `data:` line holding one line of JSON, and a blank line:

```text
event: text_delta
data: {"text": "Hello"}

```

- There is no `id:` or `retry:` field. A dropped stream is not resumed; the client shows the interrupted state (FR-CHT-014).
- No keep-alive comments are sent in this feature. A client must still ignore lines starting with `:` (standard SSE), so keep-alives can be added later without breaking it.
- Field names are `snake_case`. IDs are UUID strings.

## Events emitted in this feature

| Event | When | Payload |
|-------|------|---------|
| `run_started` | First event, always, as soon as the turn is saved | `run_id`, `thread_id`, `user_message_id`, `assistant_message_id` |
| `text_delta` | Each new fragment of the answer, in order | `text` (non-empty string) |
| `done` | The run ended normally or was stopped | `status`: `complete` or `stopped` |
| `error` | The run failed after the stream opened | `category`, `message`, `request_id` |

```json
{"run_id": "c1d2e3f4-0000-4000-8000-000000000000", "thread_id": "a1b2c3d4-0000-4000-8000-000000000000", "user_message_id": "e5f6a7b8-0000-4000-8000-000000000000", "assistant_message_id": "f9e8d7c6-0000-4000-8000-000000000000"}
{"text": "The capital of France is Paris."}
{"status": "complete"}
{"category": "model_error", "message": "The model could not answer. Please try again.", "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"}
```

Joining the `text` of every `text_delta` in order gives exactly the text saved on the assistant message.

## Order rules (FR-009, SC-003)

```text
run_started  text_delta*  ( done | error )
```

1. `run_started` is always first and appears once.
2. Zero or more `text_delta` follow. An empty answer has none and still ends with `done` `complete`.
3. A stream the client reads to the end ends with **exactly one** `done` or **exactly one** `error`, never both and never neither. Nothing follows it. The server then closes the stream.
4. If the client closes the connection, no further events are sent; the run is cancelled and saved as `error` (FR-023).

## Final event and saved status

| How the run ended | Final event | Saved status |
|-------------------|-------------|--------------|
| Model finished | `done` `{"status": "complete"}` | `complete` |
| Stop called | `done` `{"status": "stopped"}` | `stopped` |
| 120-second run limit | `error` category `timeout` | `error` |
| Model failed (after up to 2 retries before the first text) | `error` category `model_error` | `error` |
| Provider rate limit | `error` category `rate_limited` | `error` |
| Anything else (including the database failing mid-run) | `error` category `internal_error` | `error` (or left `streaming` if the database is down; the startup repair fixes it) |
| Client closed the connection | none (nobody is listening) | `error` |

## Error categories (FR-010)

`message` is fixed per category. It never holds provider names, provider error text, keys or stack traces. `request_id` is the request's `X-Request-ID`, the same one on every log line of the run, so a reported error can be found in the logs.

| `category` | `message` |
|------------|-----------|
| `model_error` | The model could not answer. Please try again. |
| `rate_limited` | The model provider is busy right now. Please wait a moment and try again. |
| `timeout` | The answer took too long and was stopped. The partial answer was kept. |
| `internal_error` | Something went wrong. Please quote the reference if you report it. |

FR-CHT-013 also names "budget exceeded" and "network failure". Budget arrives with BE-18 as a pre-stream HTTP error. Network failure is detected by the client (FE-05) and is never sent by the server.

## Events reserved for later features

Defined by FR-CHT-003 and not emitted yet. A client must ignore event names it does not know.

| Event | Arrives with |
|-------|--------------|
| `thinking_delta` | BE-17 |
| `tool_start`, `tool_end` | BE-16 |
| `title` | BE-19 |
| `usage` | BE-18 |
| `compacted` | MS4 |
