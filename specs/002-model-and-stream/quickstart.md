# Quickstart: Model and Stream

How to run the feature and check each user story by hand. The automated tests cover the same scenarios; this guide is for the manual checks listed in `test-coverage.md` and for a first look. Payloads: [contracts/](contracts/). Commands are for PowerShell on Windows; in Git Bash, replace the backtick line breaks with `\`.

## Prerequisites

- Docker Desktop running, and a local `.env` with the keys in [001](../001-backend-base/contracts/configuration.md) and [002](contracts/configuration.md) `configuration.md` (git-ignored, never committed).
- For the Ollama checks: Ollama installed on this PC and the model pulled once: `ollama pull qwen3.5:4b`. Ollama listens on port 11434, and the container reaches it at `host.docker.internal`.
- `curl.exe` (built into Windows 10 and 11). Use `curl.exe`, not `curl`, which in PowerShell is an alias for `Invoke-WebRequest`.

## 1. Automated tests (offline, free)

```powershell
docker compose build app
docker compose run --rm app pytest
docker compose run --rm app sh -c "ruff check . && ruff format --check . && mypy"
```

Expected: every test passes in under 2 minutes with no network and no key (SC-009). The tests always use the `fake` provider, whatever `.env` says.

## 2. Choose the model by configuration (User Story 1)

1. In `.env` set `LLM_PROVIDER=fake`, then run `docker compose up --build`.
   Expected: a log line `"message": "model provider", "provider": "fake", "main_model": "fake-scripted"`.
2. Stop, set `LLM_PROVIDER=ollama`, start again.
   Expected: `"provider": "ollama", "main_model": "qwen3.5:4b"`. No code was changed (SC-001).
3. Set `LLM_PROVIDER=gemini` and start.
   Expected: the app exits with `LLM_PROVIDER: must be one of fake, ollama, openai, anthropic`.
4. Set `LLM_PROVIDER=openai` with `OPENAI_API_KEY=` empty and start.
   Expected: exit with `OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)`. No key value appears.
5. Change `main:` under `ollama:` in `backend/config/models.yaml` to another model you have pulled, then `docker compose restart app`. No rebuild is needed, because Compose mounts `backend/config/` into the container read-only.
   Expected: the startup line shows the new name.
6. With `APP_ENV=production`, set `LANGSMITH_TRACING=true` and start.
   Expected: exit with `LANGSMITH_TRACING: tracing is not allowed when APP_ENV is production`.

## 3. Stream a reply (User Story 2)

With `LLM_PROVIDER=fake` and the app running:

```powershell
curl.exe -N http://localhost:8090/api/v1/chat/stream `
  -H "Content-Type: application/json" -H "X-Request-ID: manual-check-1" `
  -d '{\"text\": \"Hello\", \"client_message_id\": \"7b0c2f4e-1d3a-4c5b-9e8f-0a1b2c3d4e5f\"}'
```

Expected: `event: run_started` at once, then 75 `event: text_delta` lines arriving one word every 0.1 s (about 7.5 seconds), then `event: done` with `{"status": "complete"}` (SC-002). `-N` turns off curl's own buffering, so you see each event as it arrives.

More checks:
- **New thread each time**: repeat with a new `client_message_id` (any new UUID, for example from `[guid]::NewGuid()` in PowerShell). Each `run_started` shows a new `thread_id`.
- **Continue a thread**: add `\"thread_id\": \"<thread_id from run_started>\"`. The run log line shows `"input_messages": 3` or more.
- **Too long**: send 8,001 characters. Expected: `422 validation_error` and no stream. Exactly 8,000 is accepted.
- **Whitespace only**: `\"text\": \"   \"`. Expected: `422 validation_error`.
- **Unknown thread**: a random `thread_id`. Expected: `404 not_found`.
- **Ollama**: switch to `LLM_PROVIDER=ollama` and ask a real question. Expected: the answer streams with no long silent pause (thinking is off).
- **Ollama not running**: quit Ollama and send. Expected: `run_started`, then after the retries (about 1.5 s) `event: error` with `"category": "model_error"` and the request ID. `GET /readyz` still answers `ready`.

## 4. Saving (User Story 3)

Connect pgAdmin or `psql` to `localhost:5434` (feature 001, FR-021), or run:

```powershell
docker compose exec db psql -U chatapp -d chatapp -c "select seq, role, status, model, prompt_version, left(text, 40) from messages order by seq desc limit 6;"
```

Expected after a completed stream: the user message (`complete`) and the assistant message (`complete`, model name, `system-v1`), with the assistant message one `seq` higher.

- **During a run**: run the query while the fake reply is still streaming. Expected: status `streaming` and the text so far, at most about a second behind the stream.
- **Same client message ID again**: repeat the first `curl` exactly. Expected: `409 duplicate_message` with `details.thread_id` and `details.user_message_id`, and no new rows.

## 5. Stop and run rules (User Story 4)

Open two PowerShell windows.

1. **Stop**: in window 1 start a fake stream (about 7.5 seconds). In window 2, within those seconds:
   ```powershell
   curl.exe -X POST http://localhost:8090/api/v1/threads/<thread_id>/stop
   ```
   Expected: window 2 shows `{"stopped": true}`. Window 1 ends within a second with `event: done` and `{"status": "stopped"}`. The saved assistant text equals what window 1 showed (SC-005).
2. **Stop with nothing running**: call stop again. Expected: `{"stopped": false}`.
3. **Second send during a run**: in window 1 start a stream on an existing thread. In window 2 send another message to the same thread. Expected: `409 run_active`, while window 1 keeps streaming to `done` (SC-006).
4. **Dropped connection**: start a stream and press Ctrl+C in that window mid-stream. Expected: within 2 seconds the log shows `run ended` with `"status": "error"`, `"end_reason": "disconnect"`, and the saved message is `error` with the partial text (SC-007).
5. **Restart mid-run**: start a stream, then run `docker compose restart app` while it streams. Expected: after the restart, the log shows `interrupted runs repaired` with a count of 1, the message is `error` with its partial text, and a new message to that thread is accepted.
6. **Two threads at once**: start streams on two different threads in two windows. Both stream at full speed.

## 6. Logs (FR-026, SC-008)

```powershell
docker compose logs app | Select-String '"logger": "app.run"'
```

Expected at `LOG_LEVEL=INFO`: `run started`, `model call` and `run ended` lines with IDs, counts and durations, and no message text. With `LOG_LEVEL=DEBUG` and `APP_ENV=development`: also `run prompt` and `run answer`, with any API key shown as `***`.
