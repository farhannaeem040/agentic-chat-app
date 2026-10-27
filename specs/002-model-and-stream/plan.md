# Implementation Plan: Model and Stream

**Branch**: `002-model-and-stream` | **Date**: 2026-10-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-model-and-stream/spec.md` (clarified 2026-10-26). Owner instruction for this plan: **prioritize readability over writing fewer lines of code** (see Coding Rules).

## Summary

The backend learns to answer. `LLM_PROVIDER` and `backend/config/models.yaml` pick a LangChain chat model: Ollama with `qwen3.5:4b` by default, OpenAI, Anthropic, or our scripted `fake` model for tests. `POST /api/v1/chat/stream` checks the request, saves the turn for the development user, and streams Server-Sent Events: `run_started`, `text_delta`..., then exactly one `done` or `error`. `POST /api/v1/threads/{id}/stop` stops a run. A thread runs one reply at a time, a dropped connection cancels the run, and a restart repairs messages left `streaming`.

Approach: all model code lives in a new `app/llm/` package, the only place that knows provider names and exception types. A run is a background `asyncio.Task` that streams from the model, saves text as it grows and puts events on a queue. The HTTP response just writes those events. Stop and disconnect cancel the task, and the task alone writes the final status, so there is exactly one. Migration `0002` adds `messages.owner_id` (client message IDs unique per user) and `messages.seq` (message order). Every choice and its rejected alternatives are in [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (CON-002), unchanged.

**Primary Dependencies** (new, runtime):
- `langchain-core`: the chat model interface (`BaseChatModel`, `astream`, message classes)
- `langchain-ollama`, `langchain-openai`, `langchain-anthropic`: one package per provider
- `pyyaml`: reads `models.yaml` (already installed as a dependency of `langchain-core`; pinned because we import it)

Existing: FastAPI, Uvicorn, pydantic-settings, SQLAlchemy 2.0 (async), Alembic, psycopg 3. No new dev dependency: async tests use the `anyio` pytest plugin that ships with FastAPI's `anyio`. Versions pinned exactly at implementation time, latest stable.

**Storage**: PostgreSQL 16. One new Alembic revision, `0002` ([data-model.md](data-model.md)).

**Testing**: pytest. Unit tests need nothing. Integration tests use the test database and always the `fake` provider. Timing and concurrency tests are async and drive the ASGI app directly (research R12).

**Target Platform**: Linux containers via Docker Compose on Windows 11. Ollama runs on the host PC and is reached at `host.docker.internal:11434`.

**Project Type**: Web service (backend only; no frontend in this feature).

**Performance Goals**: `run_started` within 500 ms (p95) and at most 150 ms (p95) added per chunk, excluding model latency (FR-014). Tested with `fake`.

**Constraints**: tests offline and free (Principle II); no content in logs at INFO (Principle III); one run per thread; run limit 120 s; at most 2 retries before the first text; message at most 8,000 characters; body at most 256 KB.

**Scale/Scope**: one backend process, up to 10 concurrent runs (ASM-002), two new endpoints, one table change.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|-----------|-------|--------|
| I. Spec First | Spec approved and clarified (2 answers, 2026-10-26). Every plan item cites spec FRs, which cite SRS IDs. The one gap against the SRS (FR-AGT-007 "addable provider") was decided by the owner on 2026-10-26, and the SRS wording was updated to match (Owner Decisions, below) | Pass |
| II. Configurable, Cheap Model Use | Provider chosen by `LLM_PROVIDER` through LangChain chat models. Provider-specific code only in `app/llm/`, enforced by a layer test. Every automated test uses `fake`: no key, no network, no cost. Rules that need no model (validation, run registry, model input, error classification) are tested without one | Pass |
| III. Logging by Level | Run lines carry IDs, counts and durations only. Prompt and answer only at DEBUG. API keys and the LangSmith key are registered for masking when read. Exception messages from providers are not logged at INFO (class name only) | Pass |
| IV. User Isolation and Role Checks | Every new query takes `user_id` and filters by it. Another user's thread is `404`, the same as a missing one, tested for chat and stop. Two named exceptions: (1) the `/readyz` ping from 001; (2) the startup repair `repair_interrupted_messages` in `app/db/repair.py`, which `__main__.run()` calls with no request and no user, and which repairs every user's rows. No admin routes | Pass with one named exception |
| V. No Secrets in Code, Images or Git | API keys come from the environment variable named in `models.yaml` and are never printed. `models.yaml` holds no secrets. Startup errors name keys, never values | Pass |
| VI. Single Source of Truth | The model input is rebuilt from our tables every turn. No LangGraph checkpointer and no LangChain memory. The in-memory run registry holds only "which thread is running now", never conversation state, and is rebuilt as empty on restart, when the repair runs | Pass |
| VII. Simple Front End | No frontend | N/A |
| VIII. Small, Reviewable Changes | Four milestones (BE-04 to BE-07) become small tasks, each with its tests. `docs/status.md` updated | Pass |
| IX. Simple and Readable Above All | New structure: `app/llm/`, `app/services/` (first rules, as planned in 001), a run class with a background task, one new middleware, one new column for ordering. Each is justified in Complexity Tracking. No new framework, no DI container, no repository classes | Pass with justification |
| X. Route documentation (owner instruction, constitution v1.1.0 pending) | Both new route handlers get the docstring pattern from `api/health.py`: requirement IDs, numbered Workflow, every Returns status, a sample request, and sample responses for success and error. The stream route's sample shows the event lines (FR-027) | Pass |

**Post-design re-check (after Phase 1)**: still Pass. The design adds nothing beyond the Complexity Tracking table. The contracts keep the 001 error shape and add one optional key, `details`, used only by `duplicate_message`.

## Layer Rules

The 001 rules stay. This feature adds `llm/` beside `db/`:

```text
api/  ──calls──>  services/  ──calls──>  db/     models, sessions, query functions
routes only       business rules    └──> llm/    model config, providers, fake, streaming, prompt
```

1. `api/` reads the request, calls a service and shapes the response. It never imports `sqlalchemy`, never opens a session, and never imports a provider package. It may use `langchain_core`'s `BaseChatModel` as a type in its one dependency, `get_chat_model`.
2. `services/` holds the rules as plain async functions plus the `ChatRun` class. It calls `db/` for data and `llm/` for the model. It never imports `sqlalchemy` or a provider package.
3. `db/` holds every query. It never imports `llm/`.
4. `llm/` is the only place with provider-specific code (FR-004): building each chat model, classifying provider errors, the fake model. It never imports `db/` or `services/`.
5. The layer test (`tests/unit/test_layers.py`) is extended so that only `app/llm/` may import `langchain_ollama`, `langchain_openai`, `langchain_anthropic`, `openai`, `anthropic`, `ollama` or `httpx`, and `app/db/` may not import `app.llm`.

## Key Decisions (details and alternatives in research.md)

1. **Model access** (R1): `build_chat_model(config)` in `app/llm/providers.py` is a `match` with one visible `case` per provider: `ChatOllama`, `ChatOpenAI`, `ChatAnthropic`, `FakeChatModel`. Each is built with the `main` model, the output limit, a 60 s request timeout and `max_retries=0`. Ollama also gets `num_ctx` and `reasoning=False`.
2. **Configuration** (R2): `models.yaml` is validated by Pydantic models with unknown keys rejected. `LLM_PROVIDER` is a `Settings` field limited to the four names. The API key is read from the variable the entry names and registered for masking. `main()` checks everything before startup and prints `Configuration error` lines (exit 1) in the existing style. Compose mounts `backend/config/` read-only, so a model change needs only a restart.
3. **Fake provider** (R3): our own `FakeChatModel(BaseChatModel)` with a `FakeScript` (chunks, delay, failure point and kind, how many calls fail). Tests swap it in with `app.dependency_overrides[get_chat_model]`.
4. **Stream route** (R4): a plain FastAPI route that does every check that can fail with an HTTP error, then returns `StreamingResponse` with our 5-line SSE formatter and no-buffering headers. FastAPI's yield-based SSE was rejected because it starts the response before the checks can run.
5. **The run** (R5): `ChatRun` in `app/services/runs.py`, which is a background task, an event queue, a `cancel_reason` and a `finishing` flag. A module-level dict keyed by thread ID gives one run per thread. Stop and disconnect cancel the task, and the task writes the one final status, then leaves the registry, then sends the final event.
6. **Disconnect** (R5): the response generator's `finally` cancels the run. Starlette triggers it at once under Uvicorn's ASGI 2.3. A 1-second `is_disconnected()` check in the same loop is a second guard.
7. **Validation and limits** (R6): Pydantic request model (8,000 code points, not only whitespace, UUIDs). A new `BodySizeLimitMiddleware` answers `413 request_too_large` over 256 KB, added innermost so CORS and request IDs still apply.
8. **Errors and retries** (R7): `stream_answer()` in `app/llm/streaming.py` retries a transient error at most twice (0.5 s, 1 s), only before the first text. `classify_error()` is the one function that knows provider exception types. Out of `llm/` comes only `ModelCallError(category)`. The run limit is `asyncio.timeout(120)`.
9. **Saving** (R8): one transaction before the stream (thread, earlier messages, user message, assistant message). Then a text save at most once a second, then the final save. Duplicate client message IDs are found before saving, and the unique constraint catches a race. `owner_id` and `seq` come from migration `0002`.
10. **Restart repair** (R9, revised after `/speckit-analyze` finding I1): `__main__.run()` calls `repair_interrupted_messages(settings)` from `app/db/repair.py` right after `run_migrations`, before Uvicorn starts. It is synchronous, like the migrations, and sets every `streaming` message to `error`, keeping the text. `run()` logs the count, or returns 1 if the repair fails. The FastAPI lifespan stays free of database connections, as in 001.
11. **Model input** (R10): `build_model_input()` is a pure function. System prompt `system-v1`, earlier turns in `seq` order without failed turns or empty assistant texts, then the new message.
12. **Tracing** (R11): `LANGSMITH_TRACING` is refused outside development. The validated value is written to both LangChain variables at startup.
13. **Errors before the stream** (contracts/http-api.md): a new `ApiError(status, code, message, details=None)` exception in `app/core/errors.py`, with one handler, gives `run_active`, `duplicate_message` and `request_too_large` in the shared shape. Services raise their own exceptions (`ThreadNotFound`, `RunAlreadyActive`, `DuplicateMessage`); the route maps each to an `ApiError` in one visible `except` block per case.

## The Main Flow, Step by Step

This is the flow the code follows, so a reviewer can check the code against it.

**Startup** (`__main__.py`): settings → model configuration check → logging → `model provider` line → wait for the database → `run_migrations` → `repair_interrupted_messages` (log the count; return 1 on failure) → Uvicorn.

**`POST /api/v1/chat/stream`** (`api/chat.py` → `services/chat.py` → `services/runs.py`):
1. `BodySizeLimitMiddleware` rejects bodies over 256 KB (413). FastAPI validates `ChatStreamRequest` (422).
2. `start_chat(user_id, text, client_message_id, thread_id, chat_model)`:
   1. If `thread_id` is given, `db.threads.get_thread` must find it, or raise `ThreadNotFound` → 404.
   2. `db.messages.find_user_message(client_message_id)`. If found and its thread has an active run, raise `RunAlreadyActive` → 409 `run_active`. If found otherwise, raise `DuplicateMessage(thread_id, message_id)` → 409 `duplicate_message`.
   3. If `thread_id` is given and `runs.is_thread_running(thread_id)`, raise `RunAlreadyActive` → 409.
   4. Pick the thread ID (the given one, or a new `uuid4()`) and new `uuid4()` IDs for the user message and the assistant message, then create the `ChatRun` with all of them and register it. Steps 3 and 4 have no `await` between them.
   5. One session: create or touch the thread, read the earlier messages, `add_turn(...)` with the two message IDs from step 4, commit. On `DuplicateClientMessageError` (race), unregister and raise `DuplicateMessage`. On any other error, unregister and re-raise (500 from the middleware).
   6. Build the model input from the earlier messages, put `run_started` on the queue and start the run task.
3. The route returns `StreamingResponse(event_lines(run, request))`. `event_lines` takes each event from the queue, writes it, and stops after `done` or `error`. Its `finally` cancels the run for `"disconnect"` if the run has not ended.

**The run task** (`ChatRun.execute`):
1. Log `run started` (and `run prompt` at DEBUG).
2. Inside `asyncio.timeout(RUN_TIME_LIMIT_SECONDS)`: for each fragment from `llm.stream_answer(...)`, add it to the text, put `text_delta` on the queue, and save the text if a second has passed since the last save.
3. Set `finishing = True` as soon as step 2 ends, for any reason.
4. Decide the status and the final event from how step 2 ended (table in research R5).
5. Save the final text and status (`finish_assistant_message`). If that fails, log `run failed` and send `error internal_error`; the restart repair fixes the row.
6. Remove the run from the registry, then put the final event on the queue, then log `run ended` (and `run answer` at DEBUG).

**`POST /api/v1/threads/{id}/stop`** (`api/chat.py` → `services/chat.py`):
1. `db.threads.get_thread` must find the thread, or 404.
2. `runs.stop_thread_run(thread_id)`: if a run is active and not `finishing`, set `cancel_reason = "stop"`, cancel the task, and wait up to 1 s for it to end. Return whether a run was stopped.
3. Answer `{"stopped": true}` or `{"stopped": false}`.

## Coding Rules for This Feature

On top of CLAUDE.md and constitution Principle IX:

1. **Readability over fewer lines** (owner instruction). When a shorter form and a clearer form conflict, write the clearer one. Use a named variable for each meaningful step, an explicit `for` loop or `if`/`else` instead of a dense comprehension or conditional expression, and one function per step of the flows above. A few extra lines are fine.
2. Name things after the domain: `start_chat`, `stop_thread_run`, `ChatRun.execute`, `stream_answer`, `build_model_input`. No abbreviations beyond IDs.
3. Each step of "The Main Flow" above appears in the code in the same order, so the docstring Workflow and the code match line for line (Principle X).
4. Every unfamiliar Python construct gets a one-line comment where it first appears (table below).
5. Constants for every fixed number (contracts/configuration.md, "Fixed values"), not literals in the code.

## Python Constructs a C# Developer Will Meet (new in this feature)

| Python | Closest C# idea |
|--------|-----------------|
| `async def f(): ... yield x` (async generator) and `async for x in f()` | A method returning `IAsyncEnumerable<T>` with `yield return`, consumed by `await foreach` |
| `asyncio.create_task(coro)` | `Task.Run(...)` for async work on the same thread pool (here: the same event loop) |
| `task.cancel()` and `except asyncio.CancelledError` | `CancellationTokenSource.Cancel()` and catching `OperationCanceledException` |
| `asyncio.timeout(120)` | `cts.CancelAfter(TimeSpan.FromSeconds(120))` around the awaited work, raising `TimeoutError` |
| `asyncio.Queue` | `System.Threading.Channels.Channel<T>` |
| `ContextVar` copied into a new task | `AsyncLocal<T>` flowing into `Task.Run` |
| `match provider: case "ollama": ...` | `switch (provider) { case "ollama": ... }` |
| `class FakeChatModel(BaseChatModel)` overriding `_astream` | Subclassing an abstract base class and overriding a protected method |
| `app.dependency_overrides[get_chat_model] = ...` | Replacing a service registration in `WebApplicationFactory` for a test |
| `StreamingResponse(generator)` | Writing to `Response.Body` and flushing after each event |
| `@pytest.mark.anyio` | An `async Task` xUnit test |
| `monkeypatch.setattr(module, "RUN_TIME_LIMIT_SECONDS", 0.3)` | Overriding an options value in a test host; undone after the test |

## Project Structure

### Documentation (this feature)

```text
specs/002-model-and-stream/
├── spec.md              # Clarified 2026-10-26
├── plan.md              # This file
├── research.md          # Decisions R1 to R13, rationale, alternatives
├── data-model.md        # Revision 0002, message lifecycle, run, query functions
├── quickstart.md        # Manual checks for each user story
├── contracts/
│   ├── http-api.md      # POST /chat/stream, POST /threads/{id}/stop, new error codes
│   ├── stream-events.md # Event names, payloads, order, error categories
│   ├── model-config.md  # models.yaml, startup checks, providers, fake script
│   ├── configuration.md # New environment keys, tracing guard, fixed constants
│   └── log-format.md    # Startup and run log lines
├── checklists/requirements.md
├── tasks.md             # Created by /speckit-tasks
└── test-coverage.md     # FR-001 to FR-028 mapped to tests or manual checks (written during implementation)
```

### Source Code (repository root)

```text
docker-compose.yml                # app: extra_hosts host.docker.internal:host-gateway; ./backend/config mounted read-only
.env.example                      # LLM_PROVIDER comment, OLLAMA_BASE_URL, LANGSMITH_TRACING, LANGSMITH_API_KEY

backend/
├── config/
│   └── models.yaml               # NEW: provider entries (contracts/model-config.md)
├── app/
│   ├── __main__.py               # main(): check the model configuration; run(): log "model provider",
│   │                             #   then after run_migrations call repair_interrupted_messages() and log the count
│   ├── main.py                   # + BodySizeLimitMiddleware, chat router; lifespan builds the chat model
│   │                             #   and applies the tracing setting (no database connection, as in 001)
│   ├── api/
│   │   ├── health.py             # unchanged
│   │   ├── chat.py               # NEW: ChatStreamRequest, POST /chat/stream, POST /threads/{id}/stop,
│   │   │                         #      event_lines(), format_event()
│   │   └── dependencies.py       # NEW: get_chat_model() (overridden in tests)
│   ├── core/
│   │   ├── config.py             # + llm_provider, ollama_base_url, langsmith_tracing, langsmith_api_key and rules
│   │   ├── errors.py             # + ApiError and its handler; error_body() gains optional details
│   │   └── body_limit.py         # NEW: BodySizeLimitMiddleware (413)
│   ├── llm/                      # NEW: the only place with provider-specific code (FR-004)
│   │   ├── __init__.py
│   │   ├── config.py             # ProviderEntry, ModelConfigFile, ModelConfig, load_model_config(), ModelConfigError
│   │   ├── providers.py          # build_chat_model(), classify_error(), apply_tracing_setting()
│   │   ├── fake.py               # FakeScript, FakeChatModel, FakeTransientError, FakeRateLimitError, FakeModelError
│   │   ├── streaming.py          # stream_answer() with retry before the first text, ModelCallError, ModelCallStats
│   │   ├── prompt.py             # PROMPT_VERSION, load_system_prompt(), build_model_input(), EarlierMessage
│   │   └── prompts/
│   │       └── system-v1.md      # the system prompt text
│   ├── services/                 # NEW (planned in 001 for BE-06): business rules
│   │   ├── __init__.py
│   │   ├── users.py              # current_user_id(): the development user until BE-12
│   │   ├── chat.py               # start_chat(), stop_chat(), ThreadNotFound, RunAlreadyActive, DuplicateMessage
│   │   ├── runs.py               # ChatRun, _active_runs, is_thread_running(), stop_thread_run()
│   │   └── events.py             # RunStarted, TextDelta, Done, RunError (Pydantic models with an event name)
│   └── db/
│       ├── models.py             # Message: + owner_id, + seq; new unique constraint and index
│       ├── threads.py            # NEW: get_thread(), add_thread(), touch_thread()
│       ├── messages.py           # NEW: list_thread_messages(), find_user_message(), add_turn(), save_assistant_text(),
│       │                         #      finish_assistant_message(), DuplicateClientMessageError
│       └── repair.py             # NEW: repair_interrupted_messages(settings), synchronous like migrate.py (startup only)
├── migrations/versions/
│   └── 0002_messages_owner_and_order.py   # NEW, hand-reviewed (data-model.md)
├── requirements.txt              # + langchain-core, langchain-ollama, langchain-openai, langchain-anthropic, pyyaml
└── tests/
    ├── conftest.py               # BASE_VALUES gains llm_provider="fake" and the new fields
    ├── helpers/
    │   └── asgi_stream.py        # NEW: drive the app over raw ASGI: events as they arrive, simulated disconnect
    ├── unit/                     # NEW files: test_model_config, test_providers, test_fake_model, test_stream_answer,
    │                             #   test_model_input, test_chat_request, test_sse_format, test_body_limit, test_tracing,
    │                             #   test_route_docs; test_layers extended; test_config, test_env_example and
    │                             #   test_startup cover the new keys and the startup repair step
    └── integration/              # conftest forces llm_provider="fake"; NEW: test_chat_stream, test_chat_saving,
                                  #   test_duplicates, test_stop, test_run_rules, test_disconnect, test_restart_repair,
                                  #   test_stream_timing, test_run_logging; test_schema_rules updated for revision 0002
```

**Structure Decision**: the 001 layout and layers, plus `app/llm/` for model access (architecture section 2 "Model access") and the first `app/services/` modules. `backend/config/` is outside `app/` because it is configuration the owner edits, not code, and Compose mounts it. The system prompt sits in `app/llm/prompts/` because it is versioned with the code (`PROMPT_VERSION`).

## What We Decided NOT to Add

| Not added | Why not now | When it may come |
|-----------|-------------|------------------|
| LangGraph | No agent loop or tools in this feature; one `astream` call is the whole model step | BE-16 |
| `init_chat_model` and the `langchain` package | Explicit `case` per provider is clearer and typed (research R1); SRS FR-AGT-007 now allows one `case` per added provider (owner decision 2026-10-26) | Not planned |
| `sse-starlette` or FastAPI's yield-based SSE | Pre-stream checks must stay normal HTTP errors; our formatter is 5 lines (research R4) | Keep-alive pings, if a proxy needs them |
| Keep-alive comments in the stream | Every run sends text or ends within 120 s; no proxy in v1 | With nginx or a proxy |
| A runs table, Redis or a task queue | One process; the dict plus the restart repair is enough (ASM-002) | Several backend processes |
| tenacity or SDK retries | An 8-line loop gives "only before the first text" and an exact count (research R7) | Not planned |
| Grapheme-cluster character counting | Needs an extra package; spec FR-011 counts Unicode code points (owner decision 2026-10-26, research R6) | Not planned |
| Event IDs and resuming a dropped stream | The spec marks a drop as interrupted, not resumable (FR-CHT-014) | Not planned |
| Building the `small` model | No feature uses it yet; the entry is still validated | BE-19, MS4 |
| Token counting and usage | Out of scope | BE-18 |
| Thread endpoints (`GET /threads`, ...) | Out of scope; the database is checked directly in tests and the quickstart | BE-15 |
| A check constraint "user messages need a client ID" | The API already requires it; nothing else writes messages yet | If another writer appears |
| Real-provider tests | Principle II; real answers are checked by hand | BE-09 |

## Requirement Coverage

| Spec FR | Where |
|---------|-------|
| FR-001, FR-002, FR-003 | `core/config.py`, `llm/config.py`, `config/models.yaml`, `__main__.py`, `docker-compose.yml`; [contracts/model-config.md](contracts/model-config.md) |
| FR-004 | `llm/providers.py`; layer test |
| FR-005 | `llm/fake.py`; [contracts/model-config.md](contracts/model-config.md#fake-provider-script) |
| FR-006 | `core/config.py`, `llm/providers.py` (`apply_tracing_setting`); [contracts/configuration.md](contracts/configuration.md) |
| FR-007 | `.env.example`; `test_env_example` |
| FR-008, FR-009, FR-012, FR-013 | `api/chat.py`, `services/events.py`; [contracts/http-api.md](contracts/http-api.md), [contracts/stream-events.md](contracts/stream-events.md) |
| FR-010 | `llm/streaming.py`, `services/runs.py`; [contracts/stream-events.md](contracts/stream-events.md) |
| FR-011 | `api/chat.py` (`ChatStreamRequest`), `core/body_limit.py` |
| FR-014 | `test_stream_timing` (automated, with `fake`) |
| FR-015 | `llm/streaming.py` (retry), `llm/providers.py` (timeouts), `services/runs.py` (run limit) |
| FR-016 | `llm/prompt.py` |
| FR-017, FR-018, FR-020 | `services/chat.py`, `db/threads.py`, `db/messages.py`, revision 0002 |
| FR-019 | `services/runs.py`, `db/messages.py` |
| FR-021 | `api/chat.py`, `services/chat.py`, `services/runs.py` |
| FR-022, FR-023, FR-025 | `services/runs.py`, `api/chat.py` (`event_lines`) |
| FR-024 | `db/repair.py` (`repair_interrupted_messages`), called by `__main__.run()` after `run_migrations` |
| FR-026 | `services/runs.py`, `llm/streaming.py`; [contracts/log-format.md](contracts/log-format.md) |
| FR-027 | Docstrings on both route handlers (Principle X); `tests/unit/test_route_docs.py` checks each contains "Workflow", "Returns" and "Sample" |
| FR-028 | `tests/`; `test-coverage.md`; manual checks in [quickstart.md](quickstart.md) |

## Documents to Update During Implementation

- `docs/architecture.md`:
  - Section 1: `fake` is "a small scripted chat model on LangChain's base class".
  - Section 2.1: the real `models.yaml` shape and its location `backend/config/`.
  - Section 4: link to [contracts/stream-events.md](contracts/stream-events.md).
  - Section 5: `messages` gains owner and order, and the client message ID becomes unique per user, not per thread.
  - Section 10: the `llm/` layer and its import rule.
  - Section 11: the "003" payload point is resolved by this feature.
- `docs/srs.md`: done during planning (FR-AGT-007 wording, owner decision 2026-10-26). Nothing more.
- `.env.example`: the new keys (FR-007).
- `CLAUDE.md` Commands: nothing new; `pytest` already runs everything.
- `docs/status.md`: progress and the owner decisions below.
- `specs/001-backend-base/data-model.md`: one line under "Rules Checked by Tests", noting that revision 0002 replaces the per-thread client ID rule. A merged spec's history is kept; the line points to this feature.
- `specs/001-backend-base/test-coverage.md`: the renamed schema test (`test_same_client_message_id_is_rejected_across_threads_of_one_owner`, replacing `test_same_client_message_id_in_two_threads_is_allowed`).

## Owner Decisions (2026-10-26)

Recorded after `/speckit-analyze`. Each was an open point in the first version of this plan.

1. **Adding a fifth provider** (SRS FR-AGT-007): keep one explicit `case` in `app/llm/providers.py`. Adding a provider means installing its package, adding a `models.yaml` entry and adding that `case`. The SRS wording now says so (research R1).
2. **Character counting**: Unicode code points (Python `len`). Spec FR-011 and its edge case now say so. FE-03 counts the same way with `[...text].length` (research R6).
3. **Model names and prices for OpenAI and Anthropic**: kept as planned. They are looked up from current provider documentation during implementation (T026) and checked in BE-09.

## Complexity Tracking

| Added structure | Why needed | Simpler alternative rejected because |
|-----------------|------------|--------------------------------------|
| `app/llm/` package (5 small modules) | FR-004 and Principle II require one model-access area. Keeping config, providers, fake, streaming and prompt in separate files keeps each under about 120 lines | One `llm.py` file: about 400 lines mixing YAML parsing, four providers, a fake model and retry logic |
| `ChatRun` class with a background task and an event queue | Stop arrives on another request and must interrupt a model that is waiting for its next chunk. The final save must not be lost when the response ends (FR-021, FR-023, FR-025) | Running the model inside the response generator: stop could not send `done stopped`. A flag checked between chunks: cannot interrupt a waiting model within 1 s |
| In-process run registry (a dict) | One run per thread (FR-022) and finding the run to stop | A database or Redis lock: needed only with several processes (ASM-002) |
| `BodySizeLimitMiddleware` | Uvicorn has no body limit, and FastAPI reads the body before the route (FR-011) | A check inside the route: the body would already be in memory, and only one route would be covered |
| `messages.owner_id` (denormalized owner) | "Unique per user" needs the user on the row for a database constraint, which closes the race between two identical sends (FR-020) | An application-only check: two identical sends at the same moment could both pass |
| `messages.seq` identity column | Both messages of a turn share one `now()`, so `created_at` cannot order them (research R8) | Ordering by role as a tie-breaker: a hidden rule that breaks when a feature saves more messages per transaction |
| `ApiError` exception with `details` | Three new error codes, one of them with extra IDs, in the shared shape (FR-012, FR-020) | `HTTPException`: its handler turns any status other than 404 or 405 into code `http_<status>` and has no room for `details` |
| `tests/helpers/asgi_stream.py` (about 50 lines) | `TestClient` and `httpx`'s ASGI transport collect the whole body before returning, so stop, disconnect and timing cannot be tested with them (research R12) | Running a real Uvicorn server in tests: slower, and port handling in the container |
