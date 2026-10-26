# Contract: Configuration (Model and Stream)

Extends [001 configuration.md](../../001-backend-base/contracts/configuration.md). Every rule there still applies: names are case-insensitive, errors name the key and the rule but never the value, and `.env.example` lists every key with a one-line comment (FR-007).

## New keys read by the backend

| Key | Required | Default | Rule |
|-----|----------|---------|------|
| `LLM_PROVIDER` | no | `ollama` | `fake`, `ollama`, `openai` or `anthropic`, any letter case. The selected provider must have an entry in `backend/config/models.yaml` ([model-config.md](model-config.md)) |
| `OLLAMA_BASE_URL` | no | (the `base_url` in `models.yaml`) | `http` or `https` URL. Overrides where Ollama is reached, for example `http://localhost:11434` when the backend runs outside Docker |
| `OPENAI_API_KEY` | only when `LLM_PROVIDER=openai` | | Secret. Named by `api_key_env` in `models.yaml`. Masked in every log line |
| `ANTHROPIC_API_KEY` | only when `LLM_PROVIDER=anthropic` | | Secret. Named by `api_key_env` in `models.yaml`. Masked in every log line |
| `LANGSMITH_TRACING` | no | `false` | `true` or `false`. `true` is allowed only with `APP_ENV=development` (FR-006) |
| `LANGSMITH_API_KEY` | only when `LANGSMITH_TRACING=true` | | Secret. Masked in every log line |

`LLM_PROVIDER`, `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are already in `.env.example`; their comments are updated. `OLLAMA_BASE_URL`, `LANGSMITH_TRACING` and `LANGSMITH_API_KEY` are added.

The API key variables are not `Settings` fields. They are read by the name in `models.yaml`, for the selected provider only, so adding a provider needs no change to `Settings`.

## New cross-key rules

| Rule | Error line |
|------|------------|
| `LANGSMITH_TRACING=true` with `APP_ENV=production` | `LANGSMITH_TRACING: tracing is not allowed when APP_ENV is production` |
| `LANGSMITH_TRACING=true` with an empty `LANGSMITH_API_KEY` | `LANGSMITH_API_KEY: missing (needed when LANGSMITH_TRACING=true)` |
| The selected provider's key variable is empty | `OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)` (see [model-config.md](model-config.md)) |

## Tracing guard (FR-006)

At startup the backend writes the validated value of `LANGSMITH_TRACING` to both environment variables LangChain reads, `LANGSMITH_TRACING` and the older `LANGCHAIN_TRACING_V2`, before any model is built. A stray `LANGCHAIN_TRACING_V2=true` therefore cannot turn tracing on. When tracing is on, startup logs one WARNING. Traces may hold message text, so tracing is for development with made-up data only (NFR-PRV-005).

## Fixed values (constants, not configuration)

The spec fixes these values, so they are constants in code, not settings. Tests lower them with `monkeypatch`.

| Constant | Value | Where | Spec |
|----------|-------|-------|------|
| `MAX_MESSAGE_CHARACTERS` | 8,000 | `app/api/chat.py` | FR-011 |
| `MAX_REQUEST_BODY_BYTES` | 262,144 (256 KB) | `app/core/body_limit.py` | FR-011 |
| `RUN_TIME_LIMIT_SECONDS` | 120 | `app/services/runs.py` | FR-015 |
| `SAVE_INTERVAL_SECONDS` | 1.0 | `app/services/runs.py` | FR-019 (at least every 2 s) |
| `STOP_WAIT_SECONDS` | 1.0 | `app/services/runs.py` | FR-021 |
| `MODEL_REQUEST_TIMEOUT_SECONDS` | 60 | `app/llm/providers.py` | FR-015 |
| `RETRY_DELAYS_SECONDS` | (0.5, 1.0) | `app/llm/streaming.py` | FR-015 (at most 2 retries) |
| `PROMPT_VERSION` | `system-v1` | `app/llm/prompt.py` | FR-016, FR-019 |
