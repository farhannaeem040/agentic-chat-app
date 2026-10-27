# Contract: Log Lines (Model and Stream)

Extends [001 log-format.md](../../001-backend-base/contracts/log-format.md). The line format, the fields on every line and the masking rules are unchanged. This feature adds the optional fields `user_id`, `thread_id` and `run_id`, which 001 reserved, on every run line.

## Content rule (FR-026, Principle III)

At INFO and above, run lines carry IDs, names, counts, lengths and durations only, never message text, the prompt or model output. Only the two DEBUG lines below carry content. The API keys and `LANGSMITH_API_KEY` are registered as secrets, so they are masked anywhere they appear, at every level.

The run's lines are written from the run's background task. That task starts with a copy of the request's context (Python copies `ContextVar` values into a new task, like `AsyncLocal<T>` flowing into `Task.Run`), so every run line carries the same `request_id` as the request that started it.

## Startup lines

| Logger | Level | `message` | Fields |
|--------|-------|-----------|--------|
| `app.startup` | INFO | `model provider` | `provider`, `main_model`, `small_model`, `base_url` (null when none) |
| `app.startup` | WARNING | `third-party tracing is on: traces may hold message text. Development only.` | none |
| `app.startup` | INFO | `interrupted runs repaired` | `count` (0 when nothing needed repair). Written by `__main__.run()` after the migrations, before the server starts |
| `app.startup` | ERROR | `interrupted runs repair failed` | `exception` (masked). The process then exits with code 1, as after a failed migration |

## Run lines, logger `app.run`

| Level | `message` | Fields | When |
|-------|-----------|--------|------|
| INFO | `run started` | `run_id`, `thread_id`, `user_id`, `provider`, `model`, `prompt_version`, `input_messages` (count), `input_chars` | The run task starts |
| WARNING | `model call retry` | `run_id`, `attempt` (1 or 2), `error_type` (exception class name only, for example `APIConnectionError`), `delay_seconds` | A transient error before the first text |
| INFO | `model call` | `run_id`, `model`, `outcome` (`complete`, `cancelled`, `timeout`, `failed`), `retries`, `first_text_ms` (null if no text), `duration_ms` | The model stream ended, for any reason |
| INFO | `run ended` | `run_id`, `thread_id`, `user_id`, `status` (`complete`, `stopped`, `error`), `error_category` (null unless `error`), `end_reason` (`finished`, `stop`, `disconnect`, `timeout`, `model_error`, `internal_error`), `duration_ms`, `chunks`, `output_chars` | Exactly once per run, after the final save |
| ERROR | `run failed` | `run_id`, `thread_id`, `exception` (masked stack trace) | An unexpected error (category `internal_error`), also when the database fails mid-run |
| DEBUG | `run prompt` | `run_id`, `messages` (list of `{role, text}`, the full model input) | The run task starts |
| DEBUG | `run answer` | `run_id`, `text` (the full answer saved) | After the final save |

`error_type` is the class name only, never the exception's message, because provider error text can echo parts of the prompt.

## Request line for the stream

The existing `request` line from `app.request` is written when the stream closes, so its `duration_ms` covers the whole stream and `response_bytes` counts every event byte. At DEBUG, the existing `request detail` line includes the event stream as the response body (cut at 64 KB as before).

## Example: one run at INFO

```json
{"level": "INFO", "logger": "app.run", "message": "run started", "request_id": "manual-check-1", "run_id": "c1d2...", "thread_id": "a1b2...", "user_id": "00000000-0000-0000-0000-000000000001", "provider": "fake", "model": "fake-scripted", "prompt_version": "system-v1", "input_messages": 2, "input_chars": 214}
{"level": "INFO", "logger": "app.run", "message": "model call", "request_id": "manual-check-1", "run_id": "c1d2...", "model": "fake-scripted", "outcome": "complete", "retries": 0, "first_text_ms": 101.3, "duration_ms": 6034.8}
{"level": "INFO", "logger": "app.run", "message": "run ended", "request_id": "manual-check-1", "run_id": "c1d2...", "thread_id": "a1b2...", "user_id": "00000000-0000-0000-0000-000000000001", "status": "complete", "error_category": null, "end_reason": "finished", "duration_ms": 6051.2, "chunks": 60, "output_chars": 342}
{"level": "INFO", "logger": "app.request", "message": "request", "request_id": "manual-check-1", "method": "POST", "route": "/api/v1/chat/stream", "status": 200, "duration_ms": 6055.0, "request_bytes": 112, "response_bytes": 5120}
```

(The `ts`, `env` and `version` fields are left out above for space.)
