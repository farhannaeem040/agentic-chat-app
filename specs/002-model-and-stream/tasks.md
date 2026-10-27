---

description: "Task list for 002-model-and-stream"
---

# Tasks: Model and Stream

**Input**: Design documents from `specs/002-model-and-stream/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. FR-028 asks for automated tests of the event contract and a test or documented manual check for every FR, and the constitution says each change ships with its tests. Within each story, write the tests first and see them fail.

**Organization**: Tasks are grouped by user story. The stories build on each other in this feature: US2 streams from the model chosen in US1, US3 adds the saving rules on top of the turn saved in US2, and US4 adds stop and the run rules to the run built in US2. Each story still ends at a checkpoint that can be checked on its own.

## User Stories and Roadmap Milestones

| User story | Roadmap milestone ([roadmap](../../docs/roadmap.md)) |
|------------|------------------------------------------------------|
| US1 Choose the model by configuration (P1) | BE-04 |
| US2 Stream a reply (P1) | BE-05 |
| US3 Save the thread and messages (P2) | BE-06 |
| US4 Stop a run and keep run rules (P2) | BE-07 |

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: Which user story this task belongs to (US1 to US4 from spec.md)
- **(Req: ...)** at the end of each task: the spec FR and SC IDs it delivers (constitution Principle I). They trace to SRS IDs in [spec.md](spec.md)
- Paths are relative to the repository root. Backend code is under `backend/`.

## Rules for Every Task

- Follow the Layer Rules in [plan.md](plan.md#layer-rules): `api/` never imports `sqlalchemy` or a provider package; `services/` never imports `sqlalchemy` or a provider package; only `db/` builds queries; only `app/llm/` imports `langchain_ollama`, `langchain_openai`, `langchain_anthropic`, `openai`, `anthropic`, `ollama` or `httpx`; `db/` never imports `app.llm`.
- Follow the Coding Rules in [plan.md](plan.md#coding-rules-for-this-feature): **readability over fewer lines** (owner instruction). Use a named variable per meaningful step, and plain `for` loops and `if`/`else` instead of dense comprehensions or conditional expressions. Write one function per step of "The Main Flow, Step by Step", in the same order. Use the constants from [contracts/configuration.md](contracts/configuration.md#fixed-values-constants-not-configuration), never bare numbers.
- Principle X on every new function: a docstring with the requirement IDs and a numbered Workflow. Route handlers also list every Returns status and show a sample request and sample success and error responses, following `backend/app/api/health.py` (FR-027).
- Full type hints; `mypy --strict` must pass. Add a one-line comment on first use of any construct in the plan's "Python Constructs a C# Developer Will Meet" tables (001 and 002).
- No message text, prompt, model output or secret in logs at INFO and above (Principle III). Log provider exceptions by class name only.
- Every automated test uses the `fake` provider. No test contacts a real provider (Principle II).
- Run tests with `docker compose run --rm -v ./backend:/app -v ./.env.example:/app/.env.example app pytest`, or rebuild with `docker compose build app` after changing dependencies.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: New dependencies, Compose changes, empty packages.

- [X] T001 Add exact pins (latest stable at implementation time) to `backend/requirements.txt` for `langchain-core`, `langchain-ollama`, `langchain-openai`, `langchain-anthropic` and `pyyaml`. No other runtime packages, and no `langchain` or `langgraph` (research R13) (Req: FR-001, FR-004)
- [X] T002 [P] Update `docker-compose.yml` service `app`: add `extra_hosts: ["host.docker.internal:host-gateway"]`, with a comment that Docker Desktop already provides the name and Linux needs this line. Add the volume `./backend/config:/app/config:ro`, with a comment that a model change in `models.yaml` then needs only `docker compose restart app` (Req: FR-001, FR-002, SC-001)
- [X] T003 [P] Create empty package files `backend/app/llm/__init__.py` and `backend/app/services/__init__.py`, and the folder `backend/tests/helpers/` (no `__init__.py`; the test path root is `backend/`, so helpers import as `from tests.helpers.asgi_stream import ...`) (Req: FR-004)
- [X] T004 Rebuild with `docker compose build app` and confirm `docker compose run --rm app python -c "import langchain_core, langchain_ollama, langchain_openai, langchain_anthropic, yaml"` succeeds (Req: FR-001)

**Checkpoint**: the image builds with the provider packages; the existing 110 tests still pass.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Revision 0002, the query functions, the shared error type, the test helpers and the layer rules. Every story depends on these.

### Tests for the foundation ⚠️ write first, see them fail

- [X] T005 [P] Update `backend/tests/integration/test_schema_rules.py` for revision 0002 ([data-model.md](data-model.md#rules-checked-by-tests)). Every message row the tests insert now sets `owner_id` to the thread's owner. Replace `test_same_client_message_id_in_two_threads_is_allowed` with `test_same_client_message_id_is_rejected_across_threads_of_one_owner`, and add `test_two_owners_may_use_the_same_client_message_id`, `test_message_needs_an_owner` and `test_seq_increases_in_insert_order`. Keep `test_messages_without_client_id_never_collide` (Req: FR-020, FR-017)
- [X] T006 [P] Extend `backend/tests/integration/test_migrations.py`: the head revision is `0002`; the autogenerate comparison of models and database still finds no difference; and a new `test_revision_0002_fills_owner_and_seq_for_existing_rows`. That test migrates a fresh database to `0001` only, inserts one thread with two messages, upgrades to head, and checks both messages got `owner_id` = the thread's owner and increasing `seq` values (Req: FR-020, data-model.md revision 0002)
- [X] T007 [P] Create `backend/tests/integration/test_queries.py` for `app/db/threads.py` and `app/db/messages.py` (async tests with `@pytest.mark.anyio`, engine from `init_engine(test_database)`). Cover: `get_thread` returns `None` for another user's thread and for a missing one; `list_thread_messages` returns the user message before its assistant message and `[]` for another user; `find_user_message` finds an ID in any thread of the user and never another user's; `add_turn` creates the user message with the given `user_message_id` (`role="user"`, `status="complete"`, the client ID, text unchanged) and the assistant message with the given `assistant_message_id` (`role="assistant"`, `status="streaming"`, `text=""`, model and prompt version set), with the assistant `seq` higher; a second `add_turn` with the same client ID for the same user raises `DuplicateClientMessageError`; `finish_assistant_message` changes only a `streaming` message and leaves a final status untouched (Req: FR-017, FR-018, FR-019, FR-020, FR-025)
- [X] T008 [P] Extend `backend/tests/unit/test_errors.py`: raising `ApiError(409, "run_active", "A reply is already running in this thread. Wait for it to finish or stop it.")` from a test route answers 409 with `{"error": {"code": "run_active", "message": ..., "request_id": ...}}` and no `details` key; with `details={"thread_id": "...", "user_message_id": "..."}`, the body has `error.details` with exactly those keys; `error_body(...)` without details is unchanged (Req: FR-012, FR-020)
- [X] T009 [P] Extend `backend/tests/unit/test_layers.py` with the plan's rules: no file outside `backend/app/llm/` imports `langchain_ollama`, `langchain_openai`, `langchain_anthropic`, `openai`, `anthropic`, `ollama` or `httpx`; no file in `backend/app/db/` imports `app.llm`; `backend/app/services/` never imports `sqlalchemy` (already covered, keep it); `backend/app/api/` imports `app.db` only in `health.py` (unchanged) (Req: FR-004)

### Implementation for the foundation

- [X] T010 Update `Message` in `backend/app/db/models.py` ([data-model.md](data-model.md#change-to-message-messages-revision-0002)): add `owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))` ("Not null. Foreign key to `users.id` (no cascade, like `threads.owner_id`)") and `seq: Mapped[int] = mapped_column(BigInteger, Identity())` ("Not null. Identity column"), each with a one-line comment (identity is like `IDENTITY(1,1)`). In `__table_args__`, replace `uq_messages_thread_client_message_id` with `UniqueConstraint("owner_id", "client_message_id", name="uq_messages_owner_client_message_id")` and add `Index("ix_messages_thread_seq", "thread_id", "seq")`. Name the foreign key `fk_messages_owner_id_users`. No relationship to `User` (Req: FR-020, FR-017)
- [X] T011 Generate the revision with `docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id 0002 -m "messages owner and order"`, rename the file to `backend/migrations/versions/0002_messages_owner_and_order.py`, and edit it by hand in the five steps of [data-model.md](data-model.md#change-to-message-messages-revision-0002): add `owner_id` nullable; `UPDATE messages SET owner_id = threads.owner_id FROM threads WHERE messages.thread_id = threads.id`; make it not null and add `fk_messages_owner_id_users`; add `seq` as `sa.BigInteger()` with `sa.Identity()`; drop `uq_messages_thread_client_message_id`, then add `uq_messages_owner_client_message_id` and `ix_messages_thread_seq`. Keep the generated `downgrade()`. Add a module docstring explaining the steps (Req: FR-020, NFR-REL-002 via spec FR-017)
- [X] T012 [P] Create `backend/app/db/threads.py` with `get_thread(session, user_id, thread_id) -> Thread | None`, `add_thread(session, user_id, thread_id) -> Thread` (the ID comes from the caller; `title` and `title_source` stay null) and `touch_thread(session, thread) -> None` (sets `last_activity_at` to `func.now()`). Every query filters by `owner_id == user_id` (Req: FR-017, FR-018)
- [X] T013 Create `backend/app/db/messages.py` with `DuplicateClientMessageError(Exception)`, `list_thread_messages`, `find_user_message`, `add_turn`, `save_assistant_text` and `finish_assistant_message`, exactly as in the [data-model.md query table](data-model.md#query-functions-new-in-appdb). `add_turn(session, user_id, thread_id, user_message_id, assistant_message_id, text, client_message_id, model, prompt_version)` adds the user message with the given `user_message_id`, calls `await session.flush()` so it gets the lower `seq`, then adds the assistant message with the given `assistant_message_id`. It catches `IntegrityError` only for constraint `uq_messages_owner_client_message_id`, raises `DuplicateClientMessageError` from it, and re-raises anything else. `save_assistant_text` and `finish_assistant_message` filter by `owner_id`, `id` and `status == "streaming"`. The startup repair is not here; it is `app/db/repair.py` (T066) (Req: FR-017 to FR-020, FR-025)
- [X] T014 [P] In `backend/app/core/errors.py` add `ApiError(Exception)` with `status_code: int`, `code: str`, `message: str` and `details: dict[str, str] | None = None`; give `error_body()` an optional `details` parameter that adds `error["details"]` only when given; add the handler `api_error(request, exc) -> JSONResponse` and register it in `register_error_handlers` (Req: FR-012, FR-020)
- [X] T015 [P] Create `backend/app/services/users.py` with `current_user_id() -> uuid.UUID`, which returns `DEV_USER_ID`. Its docstring says every request acts as the development user until login replaces this function in BE-12 (Req: FR-017)
- [X] T016 [P] Create `backend/tests/helpers/asgi_stream.py` (about 50 lines, research R12): `async def open_stream(app, path, json_body, headers=None, spec_version="2.3") -> AsgiStream`, which calls the ASGI app directly in a background task. `AsgiStream` has `status`, `headers`, `async next_event(timeout) -> tuple[str, dict]` (parses one `event:`/`data:` pair as it arrives), `async all_events() -> list[tuple[str, dict]]`, `async disconnect()` (the next `receive()` returns `{"type": "http.disconnect"}`) and `async close()`. Also add `async def lifespan_app(settings)`, an async context manager that runs `create_app(settings)` inside `app.router.lifespan_context(app)` and yields the app (Req: FR-028)
- [X] T017 Make T005 to T009 pass (Req: FR-017 to FR-020, FR-024, FR-025)

**Checkpoint**: migration `0002` applies, the query functions are tested, and the existing tests pass with the updated schema rules.

---

## Phase 3: User Story 1 - Choose the model by configuration (Priority: P1) 🎯 MVP

**Goal**: `LLM_PROVIDER` and `backend/config/models.yaml` pick the chat model. A wrong configuration stops startup with a clear message, and the `fake` provider streams scripted chunks.

**Independent Test**: start the backend once with each provider value and check the `model provider` startup line; with `fake`, stream from `FakeChatModel` directly (no HTTP) and check the chunks arrive in order (spec US1).

### Tests for User Story 1 ⚠️ write first, see them fail

- [X] T018 [P] [US1] Extend `backend/tests/unit/test_config.py`: `LLM_PROVIDER` defaults to `ollama`; `FAKE` and `Ollama` are accepted and lower-cased; `gemini` fails with exactly `LLM_PROVIDER: must be one of fake, ollama, openai, anthropic`; `LANGSMITH_TRACING=true` with `APP_ENV=production` fails with `LANGSMITH_TRACING: tracing is not allowed when APP_ENV is production`; `LANGSMITH_TRACING=true` in development with an empty `LANGSMITH_API_KEY` fails with `LANGSMITH_API_KEY: missing (needed when LANGSMITH_TRACING=true)`; `secret_values()` includes `LANGSMITH_API_KEY` when set; `OLLAMA_BASE_URL` must be an `http` or `https` URL (Req: FR-001, FR-002, FR-003, FR-006)
- [X] T019 [P] [US1] Create `backend/tests/unit/test_model_config.py` for `load_model_config(settings, path)` using small YAML files written to `tmp_path`: the repository's `backend/config/models.yaml` loads and every entry is valid; the selected entry, model names and limits are returned; `OLLAMA_BASE_URL` overrides the file's Ollama `base_url`. Each error gives exactly the line in [contracts/model-config.md](contracts/model-config.md#what-startup-checks-fr-003): missing file, unknown key (`providers.ollama.contxt_window: unknown key`), missing field (`providers.openai.main: missing`), no entry for the selected provider (with the list of entries), and an empty key variable (`OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)`). Also check that the key value never appears in any message, that only the selected provider's key is required, and that a key that was read is registered for masking (a log line containing it shows `***`) (Req: FR-001, FR-002, FR-003, SC-001)
- [X] T020 [P] [US1] Create `backend/tests/unit/test_fake_model.py` (`@pytest.mark.anyio`): the default script streams its words in order; a custom `FakeScript(chunks=["a", "b", "c"])` streams `a`, `b`, `c`; `delay_seconds` waits between chunks (measured, with a tolerance); `fail_at_chunk=1` yields `a` and then raises the error for `failure` (`FakeTransientError`, `FakeRateLimitError` or `FakeModelError`); `fail_at_chunk=0` fails before any text; `failing_calls=2` fails the first two calls and succeeds on the third; `received_inputs` records the messages passed to each call; no socket is opened (patch `socket.socket.connect` to raise) (Req: FR-005)
- [X] T021 [P] [US1] Create `backend/tests/unit/test_providers.py`: `build_chat_model` for each provider builds the right class with no network call. `ollama`: `ChatOllama` with model `qwen3.5:4b`, the base URL, `num_ctx` = `context_window`, `num_predict` = `output_limit` and `reasoning=False`. `openai` (fake key `sk-test`): `ChatOpenAI` with `max_retries=0`, a 60 s timeout and `max_tokens` = `output_limit`. `anthropic` (fake key): `ChatAnthropic` with the same rules. `fake`: `FakeChatModel`. A table-driven `classify_error` test covers: status 429 and both SDKs' `RateLimitError` → `rate_limit`; connection errors, `httpx.ConnectError`, `TimeoutError`, status 500, 502, 503, 504 and 529 → `transient`; `FakeTransientError` → `transient`; `FakeRateLimitError` → `rate_limit`; `ValueError` and status 400 → `general` (Req: FR-001, FR-002, FR-004, FR-015)
- [X] T022 [P] [US1] Create `backend/tests/unit/test_tracing.py`: with the default setting, `apply_tracing_setting` sets `LANGSMITH_TRACING` and `LANGCHAIN_TRACING_V2` to `"false"`, even when `LANGCHAIN_TRACING_V2=true` was in the environment before; with tracing on in development it sets both to `"true"` and logs the WARNING from [contracts/log-format.md](contracts/log-format.md#startup-lines). Use `monkeypatch.setenv` so the environment is restored (Req: FR-006)
- [X] T023 [P] [US1] Extend `backend/tests/unit/test_startup.py`: `main()` with `LLM_PROVIDER=openai` and an empty `OPENAI_API_KEY` exits with code 1 and prints `Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):` and the key line to stderr, without contacting the database; with a valid configuration, `run()` logs `model provider` at INFO with `provider`, `main_model`, `small_model` and `base_url` before the database wait (patch `wait_for_database` to return False so it stops there) (Req: FR-003, SC-001)
- [X] T024 [P] [US1] Extend `backend/tests/unit/test_env_example.py`: `.env.example` lists `LLM_PROVIDER`, `OLLAMA_BASE_URL`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `LANGSMITH_TRACING` and `LANGSMITH_API_KEY`, each with a comment line above it. The existing check that every `Settings` field is listed then covers the new fields (Req: FR-007)

### Implementation for User Story 1

- [X] T025 [US1] In `backend/app/core/config.py` add to `Settings` ([contracts/configuration.md](contracts/configuration.md)): `llm_provider: Literal["fake", "ollama", "openai", "anthropic"] = "ollama"`, with a `mode="before"` validator that lower-cases strings (like `upper_case_log_level`); `ollama_base_url: str | None = None`, validated as an `http` or `https` URL; `langsmith_tracing: bool = False`; and `langsmith_api_key: SecretStr | None = None`. Add model validators for the two tracing rules, each with a fixed rule text and handled in `_describe`. Empty `OLLAMA_BASE_URL` and `LANGSMITH_API_KEY` count as not set (Req: FR-001, FR-002, FR-003, FR-006)
- [X] T026 [US1] Fill `backend/config/models.yaml` exactly as in [contracts/model-config.md](contracts/model-config.md#backendconfigmodelsyaml), with comments. Before writing the `openai` and `anthropic` entries, look up their current model names for `main` and `small`, context windows and prices per million tokens: Anthropic through the `claude-api` skill, OpenAI from its official model and pricing pages. Never write them from memory (research R13). Set `reasoning` to what the documentation says; BE-09 confirms it. Keep `output_limit: 2048` (Req: FR-001, FR-002)
- [X] T027 [P] [US1] Create `backend/app/llm/config.py`: Pydantic models `ProviderEntry` (fields and rules from [contracts/model-config.md](contracts/model-config.md#entry-fields), `model_config = ConfigDict(extra="forbid")`) and `ModelConfigFile` (`providers: dict[str, ProviderEntry]`); frozen dataclass `ModelConfig` (provider name, the entry, the API key as `str | None`, the effective base URL); `ModelConfigError(Exception)` carrying a list of problem lines; `MODELS_FILE = Path(__file__).resolve().parents[2] / "config" / "models.yaml"`; and `load_model_config(settings, path=MODELS_FILE) -> ModelConfig`. The loader: (1) read the file with `yaml.safe_load`; (2) validate it and turn each Pydantic error into a `models.yaml: providers.<name>.<field>: <rule>` line, never the value; (3) find the entry for `settings.llm_provider`; (4) if `api_key_env` is set, read that environment variable and fail with the `<VAR>: missing (needed when LLM_PROVIDER=<name>)` line when it is empty; (5) `register_secrets([key])`; (6) apply `OLLAMA_BASE_URL` for `ollama`. Add a `check_model_config_or_exit(settings) -> ModelConfig` that prints the `Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):` header plus the lines to stderr and exits 1, like `load_settings()` (Req: FR-001, FR-002, FR-003)
- [X] T028 [P] [US1] Create `backend/app/llm/fake.py` ([contracts/model-config.md](contracts/model-config.md#fake-provider-script)): `FakeTransientError`, `FakeRateLimitError` and `FakeModelError`; `@dataclass FakeScript` with `chunks: list[str]` (default: the about-60-word default reply split into words, each word followed by a space except the last), `delay_seconds: float = 0.0`, `fail_at_chunk: int | None = None`, `failure: Literal["transient", "rate_limit", "general"] = "general"` and `failing_calls: int | None = None`; `DEFAULT_SCRIPT = FakeScript(delay_seconds=0.1)`; `class FakeChatModel(BaseChatModel)` with `script: FakeScript`, `calls_made: int = 0` and `received_inputs: list[list[BaseMessage]]`. It implements `_llm_type`, `_generate` (joins the chunks into one `AIMessage`) and `_astream`: record the input, count the call, then for each chunk index sleep `delay_seconds`, raise the scripted failure when the index equals `fail_at_chunk` and this call is among the failing ones, and yield `ChatGenerationChunk(message=AIMessageChunk(content=chunk))` (Req: FR-005)
- [X] T029 [US1] Create `backend/app/llm/providers.py`: `MODEL_REQUEST_TIMEOUT_SECONDS = 60`; `build_chat_model(config: ModelConfig) -> BaseChatModel`, a `match config.provider:` with one `case` per provider, built exactly as in [contracts/model-config.md](contracts/model-config.md#what-each-provider-is-built-with), with `case _: raise ValueError(...)` for safety; `ErrorKind = Literal["transient", "rate_limit", "general"]` and `classify_error(error: BaseException) -> ErrorKind` following research R7 (check the fake errors first, then rate-limit types and status 429, then connection and timeout types and the 5xx/529 statuses read from a `status_code` attribute, else `general`); and `apply_tracing_setting(settings) -> None` (research R11) (Req: FR-001, FR-002, FR-004, FR-006, FR-015)
- [X] T030 [US1] Create `backend/app/api/dependencies.py` with `get_chat_model(request: Request) -> BaseChatModel`, which returns `request.app.state.chat_model`. Its docstring says tests replace it with `app.dependency_overrides[get_chat_model]` (Req: FR-005)
- [X] T031 [US1] Update `backend/app/main.py`: in `lifespan`, after `init_engine(settings)`, call `apply_tracing_setting(settings)`, then `app.state.chat_model = build_chat_model(load_model_config(settings))`. Extend the docstring Workflow (Req: FR-001, FR-006)
- [X] T032 [US1] Update `backend/app/__main__.py`: `main()` calls `check_model_config_or_exit(settings)` right after `load_settings()`; `run(settings)` calls `load_model_config(settings)` (already checked by `main()`, so it cannot fail there) and logs `model provider` at INFO (fields from [contracts/log-format.md](contracts/log-format.md#startup-lines)) after `log_startup_warnings`, and logs the tracing WARNING when tracing is on. Update both docstrings with the new steps and a sample error output (Req: FR-003, FR-006, SC-001)
- [X] T033 [P] [US1] Update `.env.example` ([contracts/configuration.md](contracts/configuration.md)): rewrite the `LLM_PROVIDER` comment (allowed values, default `ollama`, entries in `backend/config/models.yaml`, a model change needs only a restart); a comment that `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are needed only for that provider; add `OLLAMA_BASE_URL=` (empty means the file's value; example `http://localhost:11434` outside Docker), `LANGSMITH_TRACING=false` (development only, traces may hold message text) and `LANGSMITH_API_KEY=` (Req: FR-007)
- [X] T034 [US1] Update the test settings: in `backend/tests/conftest.py`, add `"llm_provider": "fake"`, `"ollama_base_url": None`, `"langsmith_tracing": False` and `"langsmith_api_key": None` to `BASE_VALUES`. In `backend/tests/integration/conftest.py`, make `test_settings` force `llm_provider="fake"` and `langsmith_tracing=False` with `model_copy(update=...)`, so the developer's `.env` (`ollama`) never reaches a test (Req: FR-005, SC-009)
- [X] T035 [US1] Make T018 to T024 pass, and run the full suite (Req: FR-001 to FR-007)

**Checkpoint**: quickstart section 2 works: each `LLM_PROVIDER` value is reported or refused correctly, and `fake` streams in a unit test with no network.

---

## Phase 4: User Story 2 - Stream a reply (Priority: P1)

**Goal**: `POST /api/v1/chat/stream` validates the request, saves the turn, and streams `run_started`, `text_delta`... and exactly one `done` or `error`, with retries, timeouts and error categories.

**Independent Test**: with `fake`, `curl -N` the endpoint and check the event order and payloads; 8,001 characters are rejected; a failing fake script gives an `error` event (spec US2).

### Tests for User Story 2 ⚠️ write first, see them fail

- [X] T036 [P] [US2] Create `backend/tests/unit/test_stream_answer.py` (`@pytest.mark.anyio`, `RETRY_DELAYS_SECONDS` patched to `(0, 0)`): a normal script yields every non-empty chunk in order with `stats.retries == 0` and `stats.first_text_ms` set; `failing_calls=2` with a transient failure at chunk 0 yields the full text with `stats.retries == 2` and logs `model call retry` twice (WARNING, `error_type` = class name only); `failing_calls=3` raises `ModelCallError` with category `model_error` after exactly 3 calls; a rate-limit failure raises `ModelCallError("rate_limited")` with no retry; a transient failure at chunk 2 raises after yielding 2 chunks, with no retry; a general failure raises `model_error` with no retry; `CancelledError` passes through unchanged (Req: FR-010, FR-015)
- [X] T037 [P] [US2] Create `backend/tests/unit/test_model_input.py` for `build_model_input` ([data-model.md](data-model.md#model-input-built-per-turn-not-saved)): the first message is the `system-v1` `SystemMessage`; earlier turns come in order as `HumanMessage`/`AIMessage`; a turn whose assistant status is `error` is left out completely; a `stopped` assistant message is included with its partial text; an assistant message with empty text is left out while its user message stays; the new text is the last `HumanMessage`, exactly as sent. `PROMPT_VERSION == "system-v1"` and `load_system_prompt()` returns the file text (Req: FR-016)
- [X] T038 [P] [US2] Create `backend/tests/unit/test_chat_request.py` for `ChatStreamRequest`: 8,000 characters are accepted; 8,001 are rejected; `"   "` and `""` are rejected; `"  hi  "` is kept exactly; an emoji counts as one character; a missing or non-UUID `client_message_id` is rejected; `thread_id` may be absent or null. Through `TestClient` (unit, no database: create the client without `with`, so the lifespan does not run; override the chat model dependency, and patch `start_chat` to fail the test if called), check that each rejection is `422 validation_error` with `fields` and without the submitted text (Req: FR-011, FR-012)
- [X] T039 [P] [US2] Create `backend/tests/unit/test_sse_format.py`: `format_event(RunStarted(...))` returns exactly `event: run_started\ndata: {...}\n\n` with the four IDs as strings; a `TextDelta` whose text contains `\n` still produces a single `data:` line; `Done` and `RunError` payloads match [contracts/stream-events.md](contracts/stream-events.md#events-emitted-in-this-feature) field for field (Req: FR-009, FR-010)
- [X] T040 [P] [US2] Create `backend/tests/unit/test_body_limit.py` (a tiny app with one POST route and `BodySizeLimitMiddleware`): `Content-Length` over 262,144 → 413 `request_too_large` in the shared shape with `X-Request-ID` and without calling the route; a chunked body that passes the limit midway → 413 and the route is not called; exactly 262,144 bytes pass; GET requests are unaffected (Req: FR-011)
- [X] T041 [P] [US2] Create `backend/tests/integration/test_chat_stream.py` (`TestClient`, chat model overridden with fake scripts). Cover: a valid message with no thread ID gives `run_started` (4 UUIDs), then `text_delta` events whose texts join to the script's text, then `done` `complete`, in that order, with nothing after; response headers `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no`; an empty answer (`chunks=[]`) gives `run_started` then `done` `complete`; a script failing at chunk 2 with `general` gives `run_started`, 2 `text_delta`, then exactly one `error` with category `model_error`, the fixed message and the `X-Request-ID` sent by the test; an always-transient script (provider unreachable, `RETRY_DELAYS_SECONDS` patched to `(0, 0)`) gives `run_started` then `error` `model_error` after 3 calls, and `/readyz` still answers; `rate_limit` gives `rate_limited`; `RUN_TIME_LIMIT_SECONDS` patched to 0.3 with a 0.1 s-delay script gives `error` `timeout`, and the saved assistant text is the partial text; an unexpected failure in our own code (the incremental save patched to raise `RuntimeError`) gives `error` `internal_error`, and an ERROR `run failed` line with a stack trace, the run ID and the same request ID (a model that raises is a `model_error`, research R7); a database failure during the run (patch the `finish_assistant_message` that `app/services/runs.py` calls to raise `OSError`) gives `error` `internal_error` and a `run failed` line, and afterwards `GET /healthz` still answers 200 and a new send on another thread completes (spec edge case "database becomes unreachable mid-run"); 8,001 characters, whitespace only and a body over 256 KB are rejected (422, 422, 413) with no rows saved; a second message with the first message's `thread_id` makes the fake receive the system prompt, the first turn and the new text (check `received_inputs`) (Req: FR-008 to FR-016, SC-002, SC-003)
- [X] T042 [P] [US2] Create `backend/tests/integration/test_run_logging.py` (`log_lines` fixture). At INFO a completed run logs `run started`, `model call` and `run ended` with the fields in [contracts/log-format.md](contracts/log-format.md#run-lines-logger-apprun) and the request's `request_id`, and no line contains the message text, the system prompt text or any answer chunk. At DEBUG (development settings) `run prompt` and `run answer` contain them. With `LLM_PROVIDER=openai` and a fake key `sk-test-secret-123` loaded through `load_model_config`, a line that includes the key shows `***` (Req: FR-026, SC-008)
- [X] T043 [P] [US2] Create `backend/tests/integration/test_stream_timing.py` (`@pytest.mark.anyio`, `tests/helpers/asgi_stream.py`, `lifespan_app`): over 100 sends with a 1-chunk fake script, the 95th-percentile time from sending the request to receiving `run_started` is under 500 ms; with a 20-chunk script and a 0.02 s delay, the 95th-percentile gap between the fake yielding a chunk (timestamps recorded by a small `FakeChatModel` subclass in the test) and the matching `text_delta` arriving is under 150 ms (Req: FR-014, SC-002)

### Implementation for User Story 2

- [X] T044 [P] [US2] Create `backend/app/llm/streaming.py` (research R7): `RETRY_DELAYS_SECONDS = (0.5, 1.0)`; `ModelCallError(Exception)` with `category: Literal["model_error", "rate_limited"]`; `@dataclass ModelCallStats` (`retries: int = 0`, `first_text_ms: float | None = None`); and `async def stream_answer(chat_model, model_input, stats, log_fields) -> AsyncIterator[str]`. It loops over attempts with an explicit `for attempt in range(len(RETRY_DELAYS_SECONDS) + 1)`: stream `chat_model.astream(model_input)`, yield each non-empty `chunk.text` and record that text has been sent; on `Exception`, classify it with `classify_error`, and either retry (transient, no text yet, attempts left: log `model call retry`, sleep, `stats.retries += 1`) or raise `ModelCallError` from the error (`rate_limit` → `rate_limited`, otherwise `model_error`). `CancelledError` is not caught (Req: FR-010, FR-015)
- [X] T045 [P] [US2] Create `backend/app/llm/prompts/system-v1.md` (a short assistant instruction: helpful, clear, Markdown when it helps; no date, name or summary yet, FR-AGT-005 comes in MS3) and `backend/app/llm/prompt.py` with `PROMPT_VERSION = "system-v1"`, `load_system_prompt() -> str` (reads `prompts/{PROMPT_VERSION}.md` next to the module), `@dataclass(frozen=True) EarlierMessage` (`role`, `text`, `status`) and `build_model_input(system_prompt, earlier_messages, new_text) -> list[BaseMessage]`. The function pairs each user message with the assistant message after it and applies the rules of research R10 in a plain `for` loop with one `if` per rule (Req: FR-016, FR-019)
- [X] T046 [P] [US2] Create `backend/app/services/events.py`: Pydantic models `RunStarted` (`run_id`, `thread_id`, `user_message_id`, `assistant_message_id`: UUID), `TextDelta` (`text: str`), `Done` (`status: Literal["complete", "stopped"]`) and `RunError` (`category: Literal["model_error", "rate_limited", "timeout", "internal_error"]`, `message: str`, `request_id: str | None`). Each has a class-level `event_name` (`ClassVar[str]`), and `Done` and `RunError` set `is_final = True`. Add `ERROR_MESSAGES: dict[str, str]` with the four fixed messages from [contracts/stream-events.md](contracts/stream-events.md#error-categories-fr-010) and `make_run_error(category) -> RunError`, which fills in the current request ID (Req: FR-009, FR-010)
- [X] T047 [US2] Create `backend/app/services/runs.py`, part 1 (research R5, plan "The run task"): `RUN_TIME_LIMIT_SECONDS = 120`; `_active_runs: dict[uuid.UUID, ChatRun] = {}`; `register_run(run)` and `unregister_run(run)`. The `ChatRun` class has the fields from [data-model.md](data-model.md#run-in-memory-not-saved), `start(chat_model, model_input)` (puts `RunStarted` on the queue, then `asyncio.create_task(self.execute(...))`) and `execute(...)`, which follows plan steps 1 to 6: log `run started` (and `run prompt` at DEBUG); stream inside `asyncio.timeout(RUN_TIME_LIMIT_SECONDS)`, putting a `TextDelta` per fragment; set `finishing = True` when streaming ends; choose the status and final event in one `match`/`if` block per outcome (`complete`; `TimeoutError` → `error` with `timeout`; `ModelCallError` → `error` with its category; other `Exception` → `error` with `internal_error`, logging `run failed` with `exc_info`); save with `finish_assistant_message` in its own session (if that fails, log `run failed` and use `internal_error`); `unregister_run(self)`; put the final event; log `model call`, `run ended` (and `run answer` at DEBUG). Keep each step in its own small method (`_stream_into_queue`, `_final_outcome`, `_save_final`, `_log_end`) (Req: FR-009, FR-010, FR-015, FR-019, FR-025, FR-026)
- [X] T048 [US2] Create `backend/app/services/chat.py`, part 1 (plan "The Main Flow"): `ThreadNotFound(Exception)` and `async def start_chat(user_id, text, client_message_id, thread_id, chat_model) -> ChatRun`, covering steps 2.1, 2.4, 2.5 and 2.6. Look up the thread when `thread_id` is given (raise `ThreadNotFound` if `None`); choose the thread ID (given or `uuid.uuid4()`) and generate `user_message_id` and `assistant_message_id` with `uuid.uuid4()`; create the `ChatRun` with all of these IDs and register it; in one `new_session()`, call `add_thread` (new) or reuse the thread, read `list_thread_messages`, `add_turn(...)` with the two message IDs, the `main` model name and `PROMPT_VERSION`, and commit; on any exception, unregister and re-raise; build the model input with `build_model_input(load_system_prompt(), earlier, text)`; `run.start(...)`; return the run. The duplicate check (US3) and the busy check (US4) are added later at the marked steps, so leave a comment at each spot (Req: FR-016, FR-017, FR-018)
- [X] T049 [P] [US2] Create `backend/app/core/body_limit.py` with `MAX_REQUEST_BODY_BYTES = 256 * 1024` and the pure ASGI middleware `BodySizeLimitMiddleware` (research R6): for HTTP requests, if `Content-Length` is larger, answer 413 at once; otherwise wrap `receive` to count body bytes and raise a private `_BodyTooLarge` when the count passes the limit, caught in `__call__` to answer 413 if the response has not started. The 413 body is `error_body("request_too_large", "The request is too large.")`. Docstring with Workflow and a sample 413 response (Req: FR-011)
- [X] T050 [US2] Create `backend/app/api/chat.py`, part 1: `MAX_MESSAGE_CHARACTERS = 8000`; `ChatStreamRequest` (`text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARACTERS)` with a validator rejecting text that is only whitespace, `client_message_id: UUID`, `thread_id: UUID | None = None`); `STREAM_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}`; `format_event(event) -> str` (`event: {name}\ndata: {json}\n\n`, JSON from `event.model_dump(mode="json")` via `json.dumps`); `async def event_lines(run) -> AsyncIterator[str]`, which takes events from `run.events` until one has `is_final`; and the route `POST /api/v1/chat/stream` (`router = APIRouter(prefix="/api/v1")`), which calls `start_chat`, maps `ThreadNotFound` to `HTTPException(404)`, and returns `StreamingResponse(event_lines(run), media_type="text/event-stream; charset=utf-8", headers=STREAM_HEADERS)`. Give the route the full Principle X docstring: requirement IDs, Workflow, Returns 200, 404, 409, 413 and 422, a sample request, a sample 200 with the event lines, and a sample 404 and 409 (Req: FR-008, FR-009, FR-011, FR-012, FR-013, FR-027)
- [X] T051 [US2] Update `backend/app/main.py`: `app.include_router(chat.router)` and `app.add_middleware(BodySizeLimitMiddleware)` **before** `CORSMiddleware`, so it runs innermost and its 413 still gets CORS, `X-Request-ID` and the security headers. Update the docstring Workflow and the middleware-order comment (Req: FR-008, FR-011)
- [X] T052 [US2] Make T036 to T043 pass, and run the full suite (Req: FR-008 to FR-016, FR-026, SC-002, SC-003, SC-008)

**Checkpoint**: quickstart section 3 works with `fake`: `curl -N` shows the events as they arrive, invalid input is rejected, and a failing script ends with one `error` event.

---

## Phase 5: User Story 3 - Save the thread and messages (Priority: P2)

**Goal**: every send is saved correctly: new or continued thread, last activity time, the assistant text saved as it grows, and a repeated client message ID never duplicates anything.

**Independent Test**: after a stream, read the database and find the thread and both messages with the right statuses; send the same client message ID twice and count the messages (spec US3).

### Tests for User Story 3 ⚠️ write first, see them fail

- [X] T053 [P] [US3] Create `backend/tests/integration/test_chat_saving.py`. A send with no thread ID creates one thread owned by `DEV_USER_ID`, one user message (`complete`, the client ID, the text exactly as sent) and one assistant message (`complete`, `model == "fake-scripted"`, `prompt_version == "system-v1"`, text = the joined deltas); a send to an existing thread moves its `last_activity_at` forward. During a run (async test with `asgi_stream`, a 0.1 s-delay script, `SAVE_INTERVAL_SECONDS` patched to 0.2), reading the database after a few deltas shows status `streaming` and text that is a prefix of the deltas received so far. A `thread_id` owned by another user (insert a second user and thread) or a random one gives 404 `not_found` and saves nothing (Req: FR-017, FR-018, FR-019, SC-004)
- [X] T054 [P] [US3] Create `backend/tests/integration/test_duplicates.py`. Repeating a request with the same `client_message_id` after its run ended gives `409 duplicate_message` with `details.thread_id` and `details.user_message_id` equal to the first send's IDs, and no new rows; 10 repeats leave exactly one user message; reusing the ID with a different `thread_id` of the same user is still `duplicate_message`; sending the same ID while its first run is still streaming (async, `asgi_stream`) gives `409 run_active` and saves nothing. Two identical first sends at the same moment (`asyncio.gather` of two `open_stream` calls) give one 200 and one `409 duplicate_message`, and leave one thread and one user message, because the unique-constraint race path works. Another user may use the same client message ID (Req: FR-020, SC-004)

### Implementation for User Story 3

- [X] T055 [US3] Extend `backend/app/services/chat.py`: add `RunAlreadyActive(Exception)` and `DuplicateMessage(Exception)` (carrying `thread_id` and `user_message_id`). In `start_chat`, step 2.2: `find_user_message`; if found and `is_thread_running(found.thread_id)` (a small helper added to `runs.py` now, also used by US4), raise `RunAlreadyActive`; if found otherwise, raise `DuplicateMessage`. In step 2.5, catch `DuplicateClientMessageError`, unregister the run, look the message up again and raise `DuplicateMessage` with its IDs; call `touch_thread` for an existing thread in the same transaction (Req: FR-018, FR-020)
- [X] T056 [US3] Extend `ChatRun` in `backend/app/services/runs.py` with incremental saving: `SAVE_INTERVAL_SECONDS = 1.0`. While streaming, after each delta, if at least `SAVE_INTERVAL_SECONDS` have passed since the last save (`time.monotonic()`), call `save_assistant_text` in a short session of its own. A failure here ends the run with `internal_error` (the startup repair fixes the row later) (Req: FR-019)
- [X] T057 [US3] Extend `backend/app/api/chat.py`: map `DuplicateMessage` to `ApiError(409, "duplicate_message", "This message was already sent.", details={"thread_id": ..., "user_message_id": ...})` and `RunAlreadyActive` to `ApiError(409, "run_active", "A reply is already running in this thread. Wait for it to finish or stop it.")`, one `except` block each. Update the route docstring's 409 samples to match [contracts/http-api.md](contracts/http-api.md#new-error-codes) (Req: FR-012, FR-020, FR-027)
- [X] T058 [US3] Make T053 and T054 pass, and run the full suite (Req: FR-017 to FR-020, SC-004)

**Checkpoint**: quickstart section 4 works: the rows are in the database, the text grows during a run, and a repeated client message ID is refused.

---

## Phase 6: User Story 4 - Stop a run and keep run rules (Priority: P2)

**Goal**: stop ends a run within a second and keeps the text; one run per thread; a dropped connection cancels the run; a restart repairs interrupted messages; exactly one final status in every race.

**Independent Test**: with a slow fake script, start a stream and call stop; send a second message to the same thread during a run; close the client mid-stream; check the final events and saved rows (spec US4).

### Tests for User Story 4 ⚠️ write first, see them fail

- [X] T059 [P] [US4] Create `backend/tests/integration/test_stop.py` (async, `asgi_stream`, a 0.1 s-delay 30-chunk script). Stop after 3 deltas returns `{"stopped": true}`, and within 1 second the stream sends `done` `stopped` and ends; the saved message is `stopped` and its text equals the joined deltas received (SC-005). Stop on an idle thread returns `{"stopped": false}` and changes nothing; stop on a random thread or another user's thread returns 404; a non-UUID ID returns 422. Race: 20 times, run a 2-chunk script with no delay and call stop right as `done` arrives; each time exactly one final event is received, the saved status is `complete` or `stopped` (never changed afterwards), and stop answers 200 (Req: FR-021, FR-025, SC-005)
- [X] T060 [P] [US4] Create `backend/tests/integration/test_run_rules.py` (async, `asgi_stream`). A second send to a thread with a running reply gets `409 run_active`, nothing new is saved, and the first stream still ends with `done` `complete`; right after `done`, a new send to the same thread is accepted (the run left the registry before the final event); two threads stream at the same time, and neither run's deltas are delayed by the other (both finish within 1.5 times a single run's duration) (Req: FR-022, SC-006)
- [X] T061 [P] [US4] Create `backend/tests/integration/test_disconnect.py` (async, `asgi_stream`). With `spec_version="2.3"`, calling `disconnect()` after 3 deltas cancels the run within 2 seconds; the fake's stream stops (it yields no more chunks, checked by its call record or a counter); the saved message is `error` with the partial text; and `run ended` logs `end_reason` `disconnect`. With `spec_version="2.4"` (where Starlette does not listen for disconnects), the 1-second `is_disconnected()` guard still cancels within 2 seconds. Race: 20 times, run a 2-chunk script with no delay and disconnect right after the last `text_delta` arrives; each time exactly one final status is saved (`complete` or `error`), it is never changed afterwards, and exactly one `run ended` line is logged (Req: FR-023, FR-025, SC-007)
- [X] T062 [P] [US4] Write the restart-repair tests (research R9). (1) Create `backend/tests/integration/test_restart_repair.py`: insert a thread with a user message and an assistant message with status `streaming` and text `"partial"` (synchronous session), plus a `complete` message elsewhere. Call `repair_interrupted_messages(test_database)`: it returns 1, the assistant message is `error` with text `"partial"`, and the `complete` message is unchanged. A second call returns 0. Then a new send to that thread through `TestClient(create_app(test_database))` is accepted and completes. (2) Extend `backend/tests/unit/test_startup.py`: with `wait_for_database` and `run_migrations` patched to succeed, `repair_interrupted_messages` patched to return 2 and `uvicorn.run` patched, `run()` calls the repair after `run_migrations` and before `uvicorn.run`, logs `interrupted runs repaired` with `count: 2`, and returns 0. With the repair patched to raise `OSError`, `run()` logs `interrupted runs repair failed` at ERROR, never calls `uvicorn.run`, and returns 1 (Req: FR-024, SC-007)

### Implementation for User Story 4

- [X] T063 [US4] Extend `backend/app/services/runs.py`: `STOP_WAIT_SECONDS = 1.0`. `ChatRun.cancel(reason: Literal["stop", "disconnect"]) -> bool` does nothing and returns `False` if the run is `finishing` or done; otherwise it sets `cancel_reason` and calls `self.task.cancel()`. In `execute`, catch `asyncio.CancelledError` around the timeout block: `stop` → status `stopped` with final event `Done(status="stopped")`; `disconnect` → status `error` and no final event, because nobody is listening ([contracts/stream-events.md](contracts/stream-events.md#final-event-and-saved-status)). Either way the final save, `unregister_run` and the `run ended` line still happen. Add `async def stop_thread_run(thread_id) -> bool` (find the run, `cancel("stop")`, then `await asyncio.wait({run.task}, timeout=STOP_WAIT_SECONDS)`, and return whether it cancelled) (Req: FR-021, FR-023, FR-025)
- [X] T064 [US4] Extend `backend/app/services/chat.py`: in `start_chat`, step 2.3, if `thread_id` is given and `is_thread_running(thread_id)`, raise `RunAlreadyActive`. Steps 2.3 and 2.4 must have no `await` between them; add a comment saying why. Add `async def stop_chat(user_id, thread_id) -> bool`: look up the thread with `get_thread` (raise `ThreadNotFound` if `None`), then `return await stop_thread_run(thread_id)` (Req: FR-021, FR-022)
- [X] T065 [US4] Extend `backend/app/api/chat.py`: `event_lines(run, request)` waits for each event with `asyncio.wait_for(run.events.get(), timeout=1.0)`; on `TimeoutError` it checks `await request.is_disconnected()` and, if so, calls `run.cancel("disconnect")` and returns; its `finally` block calls `run.cancel("disconnect")` (a no-op once the run has ended). Add the route `POST /api/v1/threads/{thread_id}/stop` returning `{"stopped": bool}` and mapping `ThreadNotFound` to 404, with the full Principle X docstring (Returns 200 both cases, 404 and 422, a sample request and sample responses) (Req: FR-021, FR-023, FR-027)
- [X] T066 [US4] Create `backend/app/db/repair.py` with `repair_interrupted_messages(settings: Settings) -> int` ([data-model.md](data-model.md#query-functions-new-in-appdb), research R9). It is synchronous, like `app/db/migrate.py`: `create_engine(settings.sync_database_url, poolclass=NullPool)`, then `with engine.begin() as connection:` run `update(Message).where(Message.status == "streaming").values(status="error")`, keep `text` unchanged, return the row count, and `engine.dispose()` in `finally`. Its docstring names it as the one unscoped query (Constitution Check, exception 2). Then update `backend/app/__main__.py` `run()`: right after `run_migrations(settings)` succeeds, call it in its own `try`. On success, log `interrupted runs repaired` with `count` (logger `app.startup`). On any exception, log `interrupted runs repair failed` at ERROR with `exc_info=True` and return 1, before Uvicorn starts. Update the `run()` docstring Workflow with the new step. `backend/app/main.py` (the lifespan) is not changed: it stays free of database connections (Req: FR-024)
- [X] T067 [US4] Make T059 to T062 pass, and run the full suite (Req: FR-021 to FR-025, SC-005 to SC-007)

**Checkpoint**: quickstart section 5 works: stop, the second-send conflict, disconnect, restart repair and two threads at once.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: static checks, documents, coverage map and the full manual run.

- [X] T068 [P] Create `backend/tests/unit/test_route_docs.py`: for every route in `app.api.chat.router` (the stream route and the stop route), the endpoint's docstring contains the words "Workflow", "Returns" and "Sample", and it names at least one `FR-` ID. Fail with the route path in the message so a missing section is easy to find (Req: FR-027)
- [X] T069 Run `docker compose run --rm app sh -c "ruff check . && ruff format --check . && mypy"` and fix every finding without `# type: ignore` unless a library type forces it (explain each one in a comment) (Req: NFR-MNT-004 via plan)
- [X] T070 Run the full suite and confirm it passes offline in under 2 minutes; if it does not, lower delays or limits in the slowest tests (`pytest --durations=10`), not the coverage (Req: SC-009)
- [X] T071 [P] Create `specs/002-model-and-stream/test-coverage.md` mapping FR-001 to FR-028 and SC-001 to SC-009 to the test (file and test name) or quickstart section that covers each, in the format of `specs/001-backend-base/test-coverage.md`. Every FR has at least one entry (Req: FR-028)
- [X] T072 [P] Update `docs/architecture.md` as listed in [plan.md](plan.md#documents-to-update-during-implementation): sections 1, 2.1, 4, 5, 10 and 11 (Req: NFR-MNT-005 via plan)
- [X] T073 [P] Update the 001 documents for revision 0002: add one line under "Rules Checked by Tests" in `specs/001-backend-base/data-model.md` saying that revision 0002 replaces the per-thread client message ID rule with a per-owner rule, linking to `specs/002-model-and-stream/data-model.md`; and in `specs/001-backend-base/test-coverage.md`, replace `test_same_client_message_id_in_two_threads_is_allowed` with `test_same_client_message_id_is_rejected_across_threads_of_one_owner` (renamed in T005), with a note pointing to this feature (Req: FR-020)
- [X] T074 Walk through [quickstart.md](quickstart.md) sections 2 to 6 with `fake` and with `ollama` (`qwen3.5:4b` pulled) and fix anything that differs; record the date and result in `test-coverage.md` under "Manual checks" (Req: FR-002, FR-028, SC-001, SC-005 to SC-007)
- [X] T075 Update `docs/status.md` and set BE-04 to BE-07 to `done` in `docs/roadmap.md` once their checks pass (Req: Principle VIII)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on Setup. Blocks every story.
- **US1 (Phase 3)**: depends on Foundational.
- **US2 (Phase 4)**: depends on US1 (the chat model, the fake provider and the test settings).
- **US3 (Phase 5)**: depends on US2 (the turn saved by `start_chat`, the run).
- **US4 (Phase 6)**: depends on US2. Independent of US3 except for `is_thread_running`, which T055 adds. If US4 is done before US3, add that helper in T063 instead.
- **Polish (Phase 7)**: after all stories.

### Within Each Story

- Tests first, and they must fail before the implementation tasks.
- `models.py` (T010) before the revision (T011); `db/messages.py` (T013) before every service.
- `llm/config.py` (T027) and `llm/fake.py` (T028) before `llm/providers.py` (T029); `providers.py` before `main.py` (T031) and `__main__.py` (T032).
- `llm/streaming.py`, `llm/prompt.py` and `services/events.py` (T044 to T046) before `services/runs.py` (T047); `runs.py` before `services/chat.py` (T048); `chat.py` before `api/chat.py` (T050).
- Tasks editing the same file run one after another: `services/runs.py` (T047 → T055 adds `is_thread_running` → T056 → T063), `services/chat.py` (T048 → T055 → T064), `api/chat.py` (T050 → T057 → T065), `main.py` (T031 → T051), `__main__.py` (T032 → T066), `tests/unit/test_startup.py` (T023 → T062), `core/config.py` (T025), `tests/conftest.py` and `tests/integration/conftest.py` (T034).

### Parallel Opportunities

- Setup: T002 and T003 together after T001.
- Foundational: all test tasks T005 to T009 together; then T012, T014, T015 and T016 together after T010 and T011.
- US1: tests T018 to T024 together; then T027, T028 and T033 together.
- US2: tests T036 to T043 together; then T044, T045, T046 and T049 together.
- US3: T053 and T054 together.
- US4: tests T059 to T062 together.
- Polish: T068, T071, T072 and T073 together.

---

## Parallel Example: User Story 2

```text
# Write the tests together:
Task: "T036 Create backend/tests/unit/test_stream_answer.py"
Task: "T037 Create backend/tests/unit/test_model_input.py"
Task: "T038 Create backend/tests/unit/test_chat_request.py"
Task: "T039 Create backend/tests/unit/test_sse_format.py"
Task: "T040 Create backend/tests/unit/test_body_limit.py"
Task: "T041 Create backend/tests/integration/test_chat_stream.py"
Task: "T042 Create backend/tests/integration/test_run_logging.py"
Task: "T043 Create backend/tests/integration/test_stream_timing.py"

# Then the independent modules:
Task: "T044 Create backend/app/llm/streaming.py"
Task: "T045 Create backend/app/llm/prompt.py and prompts/system-v1.md"
Task: "T046 Create backend/app/services/events.py"
Task: "T049 Create backend/app/core/body_limit.py"
```

---

## Implementation Strategy

### MVP First (User Story 1, then User Story 2)

1. Phase 1 Setup, Phase 2 Foundational.
2. Phase 3 (US1): the model is chosen by configuration (BE-04 check).
3. Phase 4 (US2): a reply streams (BE-05 check). This is the first point where a person can watch an answer appear, the MS1 goal.
4. Stop and check quickstart sections 2 and 3.

### Incremental Delivery

1. Setup + Foundational → schema 0002 and query functions.
2. US1 → provider by configuration (BE-04).
3. US2 → streamed reply (BE-05).
4. US3 → saving rules and duplicates (BE-06).
5. US4 → stop, run rules, disconnect, restart (BE-07).
6. Polish → static checks, coverage map, documents, full quickstart.

Commit after each task or small group, with the task IDs in the message, on branch `002-model-and-stream`.

---

## Notes

- [P] tasks touch different files and have no dependency on unfinished tasks.
- Story labels map tasks to spec.md user stories for traceability.
- Stop at any checkpoint to check that story on its own.
- If code and a spec disagree, stop and ask the owner (constitution Principle I). The plan's "Owner Decisions (2026-10-26)" are settled; if the owner revisits one, update the spec, plan and affected tasks first.
