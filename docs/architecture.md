# Architecture (high-level design)

Parent: [product brief](product-brief.md). Requirements and business rules: [srs.md](srs.md).

Status: draft v1, 2026-10-21. Details that belong to one feature (exact payloads, table columns) are finalized in that
feature's `specs/NNN-.../data-model.md` and `contracts/`. This file holds what is shared across features.

## 1. Overview

```mermaid
flowchart TB
  subgraph Browser["Browser: Angular single-page app"]
    shell["App shell, routes, guards"]
    chat["Chat, stream client, thinking panel, Recents"]
    admin["Admin users"]
    logger["Logger, error capture, request ID"]
  end
  subgraph Docker["Docker Compose, private network"]
    subgraph App["app container: FastAPI + LangGraph + built Angular files"]
      rest["REST and auth"]
      agent["Agent loop (LangGraph, tools)"]
      ctx["Context, compaction, budgets, usage"]
      log["Logging and request IDs"]
    end
    db[("db: PostgreSQL")]
  end
  openai["Model provider: OpenAI, Claude, Ollama, others"]
  Browser -->|"HTTP and SSE, one origin"| App
  App --> db
  App -->|"HTTPS, streamed"| openai
```

Key properties:
- **One origin.** The application container serves the built Angular files and the API, so cookies are first-party and no CORS setup is needed.
- **Database as the source of truth** (BR-006). The agent graph is rebuilt from the database on every turn. The server keeps no conversation state in memory.
- **Provider chosen by configuration.** `LLM_PROVIDER` selects `openai`, `anthropic`, `ollama` or `fake` (FR-AGT-007, FR-AGT-009). The backend uses LangChain chat models, which give every provider the same streaming, tool-calling and structured-output interface, so we write no client code of our own. `fake` is a small scripted chat model on LangChain's base class (`backend/app/llm/fake.py`), used for tests and offline work. Adding another provider means installing its LangChain package, adding an entry to `models.yaml` and adding one `case` to `build_chat_model` (SRS FR-AGT-007, owner decision 2026-10-26). See section 2.1.
- **No reverse proxy in v1.** nginx can be added in front of the application later without changing application code.

## 2. Components

| Component | Responsibility |
|-----------|----------------|
| Angular app | Shell and routing, chat UI, stream client (fetch-based SSE), Recents, admin users page, logger |
| REST and auth | Login, sessions, CSRF protection, user and thread endpoints, admin endpoints, client-log endpoint |
| Agent loop | LangGraph graph: model call, tool call, repeat, up to 8 rounds. Tools: `current_time`, `calculator` |
| Model access | `backend/app/llm/`: builds the LangChain chat model for the selected provider from `models.yaml` and the environment, streams answers with retries before the first text, and (from BE-17) turns reasoning output into `thinking_delta` events. The only code that knows provider names and exception types |
| Context and compaction | Builds the model input from the system prompt, the thread summary and recent messages. Compacts at about 75% of the context window |
| Usage and budgets | Records every model call, enforces the daily budget and rate limits before a run starts |
| Logging | JSON logs with request, user, thread and run IDs. Redaction of sensitive fields. Client logs received and tagged `source=frontend` |
| PostgreSQL | All application data |

### 2.1 Model providers

`backend/config/models.yaml` holds one entry per provider; `LLM_PROVIDER` picks one. Compose mounts `backend/config/`
read-only, so a change needs only `docker compose restart app`. Shape, rules and startup checks:
[specs/002-model-and-stream/contracts/model-config.md](../specs/002-model-and-stream/contracts/model-config.md).

```yaml
providers:
  ollama:                         # the default: qwen3.5:4b on this PC, thinking off
    main: qwen3.5:4b
    small: qwen3.5:4b
    base_url: http://host.docker.internal:11434   # OLLAMA_BASE_URL overrides
    context_window: 8192
    output_limit: 2048
    price_per_million_input_tokens: 0
    price_per_million_output_tokens: 0
    reasoning: false
  openai:    { api_key_env: OPENAI_API_KEY, main: gpt-6.1-sol, small: gpt-6-luna, ... }
  anthropic: { api_key_env: ANTHROPIC_API_KEY, main: claude-opus-5-5, small: claude-haiku-5-5, ... }
  fake:      { main: fake-scripted, ... }      # scripted, no model
```

Startup checks the file and the selected provider's key before anything else and stops with a clear message naming
the key or entry, never a value. Every provider is built with a 60-second request timeout and no SDK retries; the
backend retries a transient failure at most twice, only before the first text (FR-015).

Reasoning, if the provider returns any, becomes `thinking_delta` events in one place. When a provider has none, the thinking panel
shows tool steps and "Working" (FR-THK-006). Model names are chosen later and kept only in this file. There is no plugin system of our own.

## 3. Lifecycle of one message

1. The browser posts the message with a client-generated message ID to the chat endpoint. The request carries an `X-Request-ID`.
2. The server checks the session, the daily budget, the rate limit, and that the thread has no active run (BR-004, BR-005). Otherwise it returns a clear error.
3. It stores the user message and a new assistant message with status `streaming`, then opens the event stream and sends `run_started`.
4. It builds the context. If the estimated prompt is above about 75% of the model window, it compacts first and sends `compacted`.
5. It calls the model with streaming. Reasoning summary fragments become `thinking_delta`, answer fragments become `text_delta`.
6. If the model requests a tool, the server sends `tool_start`, runs the tool (20 s limit), sends `tool_end`, feeds the result back and calls the model again, up to 8 rounds.
7. The assistant message is saved as it grows. On a normal end it is marked `complete`, usage is recorded and `usage` and `done` are sent. If the title is missing it is generated and `title` is sent.
8. Stop cancels the run and marks the message `stopped`. A dropped connection cancels the run and marks the message `error` with the partial text kept.

## 4. Stream events

One event stream per turn (FR-CHT-003). Payloads, order rules and error categories: [specs/002-model-and-stream/contracts/stream-events.md](../specs/002-model-and-stream/contracts/stream-events.md).

| Event | Meaning |
|-------|---------|
| `run_started` | Run, thread and message IDs |
| `thinking_delta` | Fragment of the model's reasoning summary |
| `tool_start`, `tool_end` | Tool step with label, status and duration |
| `text_delta` | Fragment of the answer |
| `title` | Generated thread title |
| `compacted` | Number of messages summarized |
| `usage` | Input and output tokens for the run |
| `done` | Final status |
| `error` | Error category and a user-safe message with the request ID |

Responses are sent unbuffered with headers that stop intermediaries from buffering them (NFR-DEP-004).

## 5. Data model (shared tables)

| Table | Purpose | Notes |
|-------|---------|-------|
| `users` | Accounts | Credential identifier (unique, case-insensitive), display name, optional email, role, status (invited, active, disabled), password hash (Argon2id), daily token budget |
| `invite_tokens` | One-time links | Hash of token, user, purpose (invite or reset), expiry, used time. Plain token is never stored (BR-008) |
| `sessions` | Refresh tokens | Hash, user, expiry, revoked time. Rotated on use |
| `threads` | Conversations | Owner, title, title source (generated or user), last activity time |
| `messages` | Chat messages | Thread, owner, role, text, status, client message ID (unique per user), insert order (`seq`), thinking text, prompt version, model |
| `tool_steps` | Tool calls per assistant message | Name, label, status, duration, brief input and result summary |
| `summaries` | Compaction output | Thread, summary text, range of messages covered, created time |
| `usage_events` | Every model call | User, thread, message, model, kind (chat, compact, title), input and output tokens, estimated cost |
| `audit_log` | Admin actions | Actor, target, action, time |
| `settings` | Global settings | Global daily token cap |

Rules: every row owned by a user is read through a query function in `backend/app/db/` that takes the user ID and filters
by it; another user's row returns not-found like a missing one (NFR-SEC-008). There are no repository classes. Deleting a
thread or user removes related rows in one transaction with no soft delete (NFR-PRV-003).

Tables are SQLAlchemy 2.0 models (`backend/app/db/models.py`) and change only through reviewed Alembic revisions, applied
on startup (NFR-REL-002, NFR-DEP-006). Relationships use `lazy="raise"`: related rows load only when a query asks for them.
Built so far: `users` (minimal, with one development user), `threads`, `messages` (feature 001; columns in
[specs/001-backend-base/data-model.md](../specs/001-backend-base/data-model.md)). Revision 0002 (feature 002) adds
`messages.owner_id` and `messages.seq` and makes the client message ID unique per user
([specs/002-model-and-stream/data-model.md](../specs/002-model-and-stream/data-model.md)).

## 6. API (shared surface, draft)

Base path `/api/v1`. All routes need a session except login, accept-invite and health. Exact shapes are finalized per feature.

| Area | Endpoints |
|------|-----------|
| Session | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/change-password`, `POST /auth/accept-invite`, `GET /me` |
| Admin | `GET /admin/users`, `POST /admin/users`, `PATCH /admin/users/{id}`, `POST /admin/users/{id}/disable`, `.../enable`, `DELETE /admin/users/{id}`, `POST /admin/users/{id}/invite`, `GET /admin/audit`, `GET /admin/usage`, `GET and PUT /admin/settings` |
| Threads | `GET /threads`, `GET /threads/{id}`, `PATCH /threads/{id}`, `DELETE /threads/{id}` |
| Chat | `POST /chat/stream` (new or existing thread, streamed), `POST /threads/{id}/stop`, `POST /threads/{id}/regenerate`, `POST /threads/{id}/compact` |
| Usage | `GET /usage/today` |
| Logs | `POST /client-logs` |
| Operations | `GET /healthz`, `GET /readyz` (also available without the `/api/v1` prefix for container health checks) |

Every response carries `X-Request-ID` and the security headers. Every error has one shape,
`{"error": {"code", "message", "request_id"}}`, and validation errors add `fields` without the submitted values. Later
features add their own `code` values. CORS allows only `APP_ORIGIN`; a refused preflight never gets
`Access-Control-Allow-Origin`, although Starlette still sends its fixed method and header lists, which grant nothing on
their own (owner decision, 2026-10-24). Details: [specs/001-backend-base/contracts/http-api.md](../specs/001-backend-base/contracts/http-api.md).

## 7. Logging

Backend: JSON lines on stdout (and a rotating file in development) with timestamp, level, logger, message, environment,
version, request ID, user ID, thread ID and run ID. Categories: requests, authentication, admin actions, agent runs and
tool calls, compaction. Security events use a separate `security` logger. Message text, prompts, model output and thread titles are not logged at INFO and above. Setting `LOG_LEVEL=DEBUG` also logs them, plus tool inputs and results and full request and response detail, for development only, with a startup warning. `APP_ENV` (`development` or `production`, default `production`) guards this: in production a DEBUG level stops startup. Passwords, tokens, cookies, invite links and API keys are masked at every level (NFR-OBS-005).
Masking happens in the one JSON formatter, so no line can skip it, including library lines (Uvicorn, SQLAlchemy, Alembic).
Token counts (`*_tokens` numbers) and the browser tab `session_id` are deliberately left readable. SQL statements are never
logged. Format and masking rules: [specs/001-backend-base/contracts/log-format.md](../specs/001-backend-base/contracts/log-format.md).

Frontend: one `LoggerService` (no direct `console.*`), global error capture, an HTTP interceptor that stamps `X-Request-ID` and
logs failures and slow calls, and stream lifecycle logging. Warnings and errors are batched to `POST /client-logs`, which
validates, rate limits and writes them into the same log stream tagged `source=frontend`. Details: NFR-OBS-011 to 019.

The request ID shown in an error message lets any user-visible failure be traced to its log lines (NFR-OBS-019).

## 8. Security summary

Argon2id passwords, HttpOnly cookies with a 15-minute access token and a rotating 7-day refresh token, CSRF protection by
SameSite plus a custom header, login throttling, hashed single-use invite tokens, sanitized Markdown, strict input limits,
user-scoped data access with tests, server-side role checks on every admin route, no secrets in images or code. Full list:
section 4.1 of [srs.md](srs.md).

## 9. Deployment

Docker Compose with two services (NFR-DEP-001 to 012):

| Service | Build | Published | Notes |
|---------|-------|-----------|-------|
| `db` | `postgres:16-alpine` | `127.0.0.1:5434` only (local tools such as pgAdmin; never other computers) | Named volume `pgdata`, health check `pg_isready` |
| `app` | One multi-stage Dockerfile: build Angular, then copy the output into the Python image | `${WEB_PORT:-8090}` | Runs as non-root, applies migrations on start, serves API and Angular files, health check on `/readyz`. Starts after `db` is healthy |

Single-page-app handling: the backend serves `index.html` for unknown non-API paths, and `/api/...` always takes priority.

Run: create a local `.env` (git-ignored, never committed), then `docker compose up --build` and open `http://localhost:8090`.
First admin: `docker compose run --rm app python -m app.cli seed-admin` (prints a one-time invite link).

Development: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up` runs the backend with reload and the Angular
dev server (`ng serve`) with a proxy for `/api`. Extra ports are published on loopback only.

Configuration is by environment variables only, kept in the local `.env`; every key is documented in the features'
`contracts/configuration.md` (constitution v1.1.0, Principle V). Logs rotate at 10 MB x 5 files.
Backup: `pg_dump` through `docker compose exec db`.

## 10. Planned repository layout

```
agentic-chat-app/
├── CLAUDE.md, README.md, docker-compose.yml, .env (local only, git-ignored)
├── .claude/skills/project-context/
├── .specify/                (Spec Kit: constitution, templates, scripts)
├── docs/                    (this folder)
├── specs/                   (one folder per feature: spec, plan, tasks, contracts, data-model)
├── backend/                 (app/ api, services, db, core; migrations/; tests/; config/models.yaml)
├── frontend/                (Angular: src/app/{auth,chat,admin,shell,shared}; styles.css tokens)
└── tests/                   (end-to-end tests across both apps)
```

Backend layers stay separate (NFR-MNT-002), the controller → service → data shape a C# developer expects:

```text
api/  ──calls──>  services/  ──calls──>  db/     SQLAlchemy models, sessions, query functions
routes only       business rules    └──> llm/    model config, providers, fake model, streaming, prompt
```

- `api/` holds FastAPI routes only. It never imports SQLAlchemy or opens a session.
- `services/` holds business rules as plain async functions (and the `ChatRun` class for a reply in progress). A
  service opens a session, calls `db` query functions and commits. Created in feature 002.
- `db/` holds the models, the engine and session factory, and every query. It never imports `llm/`.
- `llm/` (feature 002) is the only place with provider-specific code: only it may import `langchain_ollama`,
  `langchain_openai`, `langchain_anthropic`, `openai`, `anthropic`, `ollama`, `httpx` or `httpx2`.
- `core/` holds cross-cutting code: configuration, logging, masking, the request middleware and the error shape.
- Named exceptions: `/readyz` calls `db.session.ping_database()` directly, because a readiness ping has no rule; and
  the startup repair `db.repair.repair_interrupted_messages()` (run by `__main__.run()`) is the one query not scoped to
  a user (feature 002).
  A unit test (`backend/tests/unit/test_layers.py`) enforces these imports.
- SQLAlchemy plays the part of EF Core and Alembic the part of EF Migrations, kept to their plain parts: no repository
  classes, no unit-of-work wrapper, no lazy loading. Model access is in `llm/` (feature 002); the agent loop arrives
  with BE-16.

Angular components hold presentation only and call services (NFR-MNT-003).

## 11. Open points

- Whether the configured provider and model return reasoning summaries (ASM-001). Verified early in MS3, and MS1 works without it.
- Adding nginx or another proxy, TLS and a production deployment: later.
