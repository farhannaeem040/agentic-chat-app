# Research: Model and Stream

Each entry: decision, rationale, alternatives considered. The Technical Context in [plan.md](plan.md) has no open "NEEDS CLARIFICATION" item; the points that needed a decision are settled here.

Facts checked in the current image (FastAPI 0.162.0, Starlette 1.9.0, Uvicorn 0.54.0, 2026-10-26):
- FastAPI ships `fastapi.sse` (`EventSourceResponse`, `ServerSentEvent`). A path operation that `yield`s events starts the response first and runs the generator afterwards.
- Uvicorn reports ASGI `spec_version` 2.3, so Starlette's `StreamingResponse` listens for `http.disconnect` while streaming and cancels the body generator as soon as the client goes away.

## R1. Model access: LangChain chat models, one explicit case per provider

**Decision**: one package, `app/llm/`, holds all model code. `build_chat_model(model_config)` is a `match` on the provider name with one `case` per provider: `ChatOllama`, `ChatOpenAI`, `ChatAnthropic` and our `FakeChatModel` (R3). Each case passes the model name for the `main` role, the base URL, the output limit, a request timeout (R7), and `max_retries=0` (our own retry, R7). `ChatOllama` also gets `num_ctx` from the context window and `reasoning` from the `reasoning` flag (`false` for `qwen3.5:4b`, so no silent thinking phase). The `small` role is read and checked but not built until a feature uses it (BE-19, MS4).

Everything outside `app/llm/` sees only LangChain's `BaseChatModel` interface (`astream`) and our own `ModelCallError` (R7). A unit test fails if any file outside `app/llm/` imports `langchain_ollama`, `langchain_openai`, `langchain_anthropic`, `openai`, `anthropic`, `ollama` or `httpx` (FR-004).

**Rationale**: the four constructors take different argument names (`num_predict` against `max_tokens`, `reasoning` only on Ollama). With one visible `case` each, a reader sees exactly what is sent to each provider, and mypy checks every argument. This is the "provider behind an interface" of NFR-MNT-002, using the interface LangChain already gives (constitution Principle II, architecture section 1).

**Alternatives considered**:
- LangChain's `init_chat_model(model, model_provider=...)`: a new provider would need only a YAML entry, but it needs the large `langchain` package (not just `langchain-core`), provider-specific arguments would move into untyped YAML, and errors show up only at run time. **Owner decision (2026-10-26)**: keep the explicit `case`. SRS FR-AGT-007 now reads that another provider is added by installing its package, adding a configuration entry and adding one `case` (about 8 lines) to `app/llm/providers.py`. `init_chat_model` can still replace the `match` later without touching anything outside `app/llm/`.
- A provider class hierarchy of our own (`OllamaProvider`, `OpenAIProvider`, ...): repeats what LangChain already does. Architecture section 2.1 says "no plugin system of our own".

## R2. Model configuration file

**Decision**: `backend/config/models.yaml`, read with PyYAML (`yaml.safe_load`) and checked with Pydantic models (`ModelConfigFile`, `ProviderEntry`). This is the same idea as an `appsettings.json` section bound to typed options. The file has one entry per provider under `providers:` with `main`, `small`, `api_key_env` (optional), `base_url` (optional), `context_window`, `output_limit`, `price_per_million_input_tokens`, `price_per_million_output_tokens` and `reasoning`. Unknown keys are rejected so a typo cannot silently fall back to a default. Shape: [contracts/model-config.md](contracts/model-config.md).

- `LLM_PROVIDER` is a new `Settings` field: `Literal["fake", "ollama", "openai", "anthropic"]`, default `ollama`, accepted in any letter case (lower-cased first, as `LOG_LEVEL` is upper-cased). A wrong value gives the existing error line `LLM_PROVIDER: must be one of fake, ollama, openai, anthropic` (FR-003, User Story 1 scenario 3).
- `OLLAMA_BASE_URL` (optional `Settings` field) overrides the file's Ollama `base_url` (FR-002).
- The API key is read from the environment variable that the selected entry names in `api_key_env`, for the selected provider only. Its value is registered with the log masking (`register_secrets`) the moment it is read, so it is masked like `POSTGRES_PASSWORD` (Principle III).
- `main()` in `__main__.py` checks the file right after `load_settings()` and before anything else. A problem prints `Configuration error...` lines naming the key or file entry, never a value, and exits 1. This is the same style and exit code as the existing settings errors (FR-003). Startup never contacts the provider. Once valid, startup logs `model provider` at INFO with the provider and model names (User Story 1 scenario 2).
- The model configuration and chat model are built again in the FastAPI lifespan (`create_app`), so tests that call `create_app(settings)` get the same path.

**Rationale**: the roadmap and architecture already name `models.yaml`. PyYAML is already installed as a dependency of `langchain-core`; we pin it because we import it. YAML allows comments, which this file needs (why `reasoning: false`, what each price means). Pydantic gives the same "key: rule" error messages the settings already use.

**Alternatives considered**:
- TOML with the built-in `tomllib`: no extra package, but the documents say `models.yaml`, and PyYAML is installed anyway.
- JSON: familiar from `appsettings.json` but has no comments.
- API keys as `Settings` fields (`openai_api_key: SecretStr`): masking would come for free, but `api_key_env` in the file would then be ignored, and FR-001 asks for the variable name to come from the file.

## R3. The fake provider

**Decision**: our own `FakeChatModel(BaseChatModel)` in `app/llm/fake.py` (about 60 lines), driven by a `FakeScript` dataclass. The script sets the chunks, a delay between chunks, an optional failure at a chosen chunk index of a chosen kind (`transient`, `rate_limit`, `general`), and how many calls fail before one succeeds (for the retry tests). It implements `_astream` (async streaming) and `_generate` (required by the base class). No network, no key. With `LLM_PROVIDER=fake` and no test script, it streams a fixed default reply word by word, 0.1 s apart (75 words, about 7.5 seconds), so stop can be tried by hand with `curl`. Shape: [contracts/model-config.md](contracts/model-config.md#fake-provider-script).

Tests choose a script by overriding one FastAPI dependency: `app.dependency_overrides[get_chat_model] = lambda: FakeChatModel(script=...)`. This is the same as replacing a service registration in an ASP.NET test host.

**Rationale**: FR-005 needs delays and failures at a chosen point. LangChain's `GenericFakeChatModel` and `FakeListChatModel` stream fixed text but cannot pause or fail mid-stream. Subclassing `BaseChatModel` means the fake goes through exactly the same `astream` path as a real model.

**Alternatives considered**: wrapping `GenericFakeChatModel` and adding the delay and failure around it (two classes to understand instead of one); mocking `astream` in each test (tests would not exercise the real model interface). Architecture section 1 says "`fake` is LangChain's scripted fake chat model"; it is updated to "a small scripted chat model on LangChain's base class".

## R4. Stream transport: Server-Sent Events from a plain route

**Decision**: `POST /api/v1/chat/stream` is a normal `async def` route. It validates the body, calls the service that does every check that can fail with an HTTP error (not-found, run already active, duplicate), and only then returns `StreamingResponse(event_lines(...), media_type="text/event-stream")`. Each event is two lines, `event: <name>` and `data: <one-line JSON>`, plus a blank line. A 5-line `format_event()` writes them; `json.dumps` without indentation never writes a newline, so `data:` is always a single line. Headers: `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no` (FR-013, NFR-DEP-004), plus the usual `X-Request-ID` and security headers from the existing middleware. The middleware is a pure ASGI middleware, so it passes each chunk on at once. Payloads: [contracts/stream-events.md](contracts/stream-events.md).

**Rationale**: FR-012 says that errors found before the stream opens are normal HTTP errors. With FastAPI's yield-based SSE (`response_class=EventSourceResponse`), the response has already started when the generator body runs, so a 404 or 409 could no longer be sent. The checks would have to move into a FastAPI dependency, which hides the main flow of the route. A plain route reads top to bottom: check, start, stream.

**Alternatives considered**:
- `fastapi.sse` with the checks in a dependency: it adds keep-alive comments every few seconds, but the control flow is harder to follow, and keep-alives are not needed yet. A run sends text or ends within 120 s, and there is no proxy in v1.
- `sse-starlette`: an extra dependency for the same few lines.
- WebSockets: the architecture fixes SSE over `fetch` (FE-04).

## R5. The run: a background task, an event queue and an in-process registry

**Decision**: `app/services/runs.py` holds a `ChatRun` class and a module-level registry `_active_runs: dict[UUID, ChatRun]`, keyed by thread ID.
- A `ChatRun` carries its IDs, an `asyncio.Queue` of events, its `asyncio.Task`, a `cancel_reason` (`None`, `"stop"` or `"disconnect"`) and a `finishing` flag.
- The service creates the run, registers it, saves the turn, then starts `run.task = asyncio.create_task(run.execute(...))`. The task streams from the model, saves text as it grows, saves the final status, removes itself from the registry, and puts the final event (`done` or `error`) on the queue. Removing itself comes before the final event, so a caller who has seen `done` can send the next message at once.
- The HTTP response reads events from the queue and writes them (R4). It never touches the model or the database.
- **Stop** (`POST /threads/{id}/stop`) checks thread ownership in the database, then looks up the registry. If a run is active and not yet `finishing`, it sets `cancel_reason = "stop"` and calls `task.cancel()`. Then it waits up to 1 second for the task to end, so the final status is saved when stop returns.
- **Disconnect**: the response generator's `finally` block calls `run.cancel("disconnect")` if the run has not ended. Starlette runs it when the client goes away (see the facts at the top). As a second guard that does not depend on Starlette's ASGI-version behaviour, the generator waits for each event with a 1-second timeout and checks `await request.is_disconnected()` whenever the timeout passes. Either path cancels within 2 seconds (FR-023).
- **Exactly one final status** (FR-025): only the run task writes the final status. As soon as the model stream ends, for any reason, the task sets `finishing = True` before its next `await`. Stop and disconnect cancel only while `finishing` is `False`. asyncio runs one piece of code at a time on one thread, so this check-and-set cannot interleave. Each cause maps to one status: model finished → `complete`; `CancelledError` with reason `stop` → `stopped`; with reason `disconnect` → `error`; `TimeoutError` from the run limit → `error` (timeout category); `ModelCallError` → `error` (its category); any other exception → `error` (internal category, logged with the stack trace).
- **One run per thread** (FR-022): checking `thread_id in _active_runs` and inserting the new run happen with no `await` in between, so two requests cannot both pass. A brand-new thread gets its UUID in Python before it is saved, so it is registered the same way. The user and assistant message IDs are also generated in Python when the run is created and passed to `add_turn`, so the run holds every ID it sends in `run_started` from the start.

**Rationale**: stop arrives on a different HTTP request, so the run must be something that request can find and cancel. Cancelling an `asyncio.Task` stops the provider call at once, even while it waits for the next chunk; LangChain closes the underlying HTTP stream on cancellation. The queue keeps the response loop trivial, and the response can end without losing the run's final database write. One process runs (ASM-002), so a dictionary is enough. The restart repair (R9) covers what the process loses when it stops. A class is used because a run has state and three operations (execute, cancel, the final save); a C# reader expects that as a class.

**Alternatives considered**:
- Running the model inside the response generator: stop would have to cancel the response itself, and then `done stopped` could not be sent.
- A `stop_requested` flag checked between chunks: it cannot interrupt a model that is waiting for its next chunk, so it misses the 1-second limit.
- A database-backed run table or Redis: needed only with several backend processes, which v1 does not have.

## R6. Request validation and limits

**Decision**:
- **Body** (`ChatStreamRequest`, Pydantic): `text: str` (1 to 8,000 characters, at least one non-whitespace character, saved exactly as sent), `client_message_id: UUID` (required), `thread_id: UUID | None`. Errors use the existing 422 `validation_error` shape, which never echoes the value.
- **Characters** are counted as Unicode code points (Python `len`, Pydantic `max_length`), as spec FR-011 now states (owner decision 2026-10-26). This matches what users see for all ordinary text, including accented letters and single emoji. A combined emoji (for example a family emoji built from several code points) counts as several. FE-03 must count the same way (`[...text].length` in TypeScript, not `text.length`). Counting grapheme clusters was rejected: it would need an extra package (`regex`) on the backend and `Intl.Segmenter` on the frontend.
- **Body size**: a small pure ASGI middleware, `BodySizeLimitMiddleware` in `app/core/body_limit.py`, rejects a body over 256 KB with `413 request_too_large`. It rejects at once when `Content-Length` is larger, and otherwise counts bytes as they arrive. It applies to every route (NFR-SEC-011 is global) and is added innermost, so the error still gets CORS, `X-Request-ID` and the security headers. The route never runs, so nothing is saved.

**Rationale**: Uvicorn has no body limit of its own, and FastAPI reads the whole body before the route runs, so the limit must sit in front of the route. A separate middleware keeps the existing request middleware unchanged.

**Alternatives considered**: reading the raw body inside the route (only that route would be protected, and the route would have to parse JSON itself); adding the check to `RequestContextMiddleware` (mixes two jobs in a class that is already long).

## R7. Timeouts, retries and error categories

**Decision**: `app/llm/streaming.py` has `stream_answer(chat_model, model_input, stats, log_fields)`, an async generator that yields text fragments. `stats` (`ModelCallStats`) collects the retry count and the time to the first text for the `model call` log line. `log_fields` is a small dict of IDs (`run_id`, `thread_id`) added to each `model call retry` line, so `app/llm/` needs no knowledge of runs:
- It calls `chat_model.astream(model_input)` and yields each chunk's `.text` that is not empty. `.text` is LangChain's provider-neutral text of a chunk; Anthropic sends a list of content blocks, OpenAI and Ollama send a string.
- **Retry before the first text** (FR-015): if the call fails before any text was yielded and the error is transient, it waits `RETRY_DELAYS_SECONDS = (0.5, 1.0)` and tries again, at most twice. Once any text was yielded, it never retries, so the answer is never repeated. Provider clients are built with `max_retries=0` so retries are not doubled and the count in the log is the true count.
- **Classification**: `classify_error(error)` in `app/llm/providers.py`, the only place that knows provider exception types. `rate_limit`: HTTP status 429, `openai.RateLimitError`, `anthropic.RateLimitError`, `FakeRateLimitError`. `transient`: connection and timeout errors (`openai.APIConnectionError`, `anthropic.APIConnectionError`, `httpx.TransportError`, `ConnectionError`, `TimeoutError`), HTTP status 500, 502, 503, 504 or 529 (Anthropic "overloaded"), and `FakeTransientError`. Everything else: `general`.
- **What leaves `app/llm/`**: `ModelCallError(category)` with category `model_error` (general, or transient after the retries ran out, as for "Ollama is not running") or `rate_limited`. The original exception is chained for the log but never sent to the client.
- **Per-call timeout**: every provider client gets `MODEL_REQUEST_TIMEOUT_SECONDS = 60` (connect and read).
- **Run limit**: the run task wraps the model stream in `asyncio.timeout(RUN_TIME_LIMIT_SECONDS)` (120). On expiry the partial text is kept, the status is `error` and the category is `timeout` (FR-015, User Story 2 scenario 6).
- **Event categories** (FR-010): `model_error`, `rate_limited`, `timeout`, `internal_error`. Each has a fixed, user-safe message (table in [contracts/stream-events.md](contracts/stream-events.md)). `internal_error` also covers a database failure during the run (edge case in the spec).

**Rationale**: LangChain's `.with_retry()` does not retry a stream safely (it could retry after text was already sent), and the SDKs' own retries cannot be counted or limited to "before the first chunk". Keeping classification in one function lets the fake provider's errors exercise exactly the same path as the real ones.

**Alternatives considered**: tenacity (an extra dependency for an 8-line loop); SDK built-in retries (not visible, cannot be limited to before the first chunk, do not exist for Ollama).

## R8. Saving the turn, duplicates and message order

**Decision**:
- **Before the stream opens**, one transaction: create the thread (new) or update its `last_activity_at` (existing), read the thread's earlier messages for the model input, insert the user message (`complete`, with its client message ID) and the assistant message (`streaming`, with model name and prompt version), and commit (FR-018).
- **Incremental save** (FR-019): the run task saves the assistant text with a short session of its own at most once per `SAVE_INTERVAL_SECONDS = 1.0` while text arrives (the spec asks for at least every 2 seconds), and in full with the final status. A save is one `UPDATE` by primary key and owner.
- **Duplicate client message ID** (FR-020, clarified 2026-10-26): before saving, the service looks for a user message with that client message ID for this user. If its thread has an active run, the answer is `409 run_active`. Otherwise it is `409 duplicate_message` with the existing thread and message IDs. A race between two identical first sends is caught by the database: the unique constraint `(owner_id, client_message_id)` (data-model.md) makes the second insert fail. The `db` function turns that `IntegrityError` into `DuplicateClientMessageError`, and the service answers `duplicate_message` in the same way.
- **Owner on messages**: migration `0002` adds `messages.owner_id`, filled from `threads.owner_id`. This is needed because "unique per user" cannot be enforced while the user is only reachable through the thread. Every message query can then filter by owner directly (Principle IV).
- **Order**: migration `0002` adds `messages.seq`, a `bigint` identity column (like `IDENTITY(1,1)` in SQL Server). History is read `ORDER BY seq`. The user message is flushed before the assistant message is added, so the user message always gets the lower number.

**Rationale**: `created_at` uses `now()`, which in PostgreSQL is the transaction start time, so the user and assistant messages of one turn get the same timestamp and cannot be ordered by it. An identity column states the order directly. Only one run per thread exists at a time, so inserts within a thread never interleave.

**Alternatives considered**: ordering by `created_at` and then by role (works for one user and one assistant message per turn, but is a hidden rule that breaks when a later feature saves more than one message in a transaction); `clock_timestamp()` (two rows inserted by one statement can still get the same microsecond); checking duplicates only in the application (two identical sends at the same moment could both pass).

## R9. Repair after a restart

**Decision** (revised 2026-10-26 after `/speckit-analyze`, finding I1): `__main__.run()` calls `repair_interrupted_messages(settings) -> int` from the new module `app/db/repair.py`, right after `run_migrations(settings)` and before Uvicorn starts. The function is synchronous, like `run_migrations`: it opens a short-lived engine (`create_engine(settings.sync_database_url, poolclass=NullPool)`) and runs one `UPDATE messages SET status = 'error' WHERE status = 'streaming'` in a transaction. That keeps each message's saved text, and the function returns the number of rows changed. `run()` logs `interrupted runs repaired` with the count at INFO. If the repair fails, `run()` logs `interrupted runs repair failed` at ERROR with the exception and returns 1, the same way a failed migration stops startup (FR-024).

This is the one query not scoped to a user. It is an operational repair of every user's rows at startup, with no request and no user, and it is named as the second exception in the Constitution Check.

**Rationale**: with one process, any `streaming` message at startup belongs to a run that died with the previous process. The repair is a startup step like migrations: it runs once, before anything is served, after the database is known to answer. The FastAPI lifespan stays free of database connections, as in feature 001 (`init_engine` opens none), so the unit tests that start the app with no database (`tests/unit/test_health_without_database.py`, `tests/unit/test_request_context.py`) keep working.

**Alternatives considered**:
- Doing it in the lifespan (the first version of this plan): the lifespan would need a database connection, which breaks those unit tests and the 001 rule that startup does not connect until `run()` has waited for the database.
- A periodic sweeper: not needed with one process.

## R10. Model input

**Decision**: `app/llm/prompt.py` has `PROMPT_VERSION = "system-v1"`, reads `app/llm/prompts/system-v1.md`, and has `build_model_input(system_prompt, earlier_messages, new_text) -> list[BaseMessage]`. It returns a `SystemMessage`, then the earlier turns, then a `HumanMessage` for the new text (FR-016). Rules for earlier turns, applied in `seq` order:
- An assistant message with status `error` and the user message it answered are both left out (clarified 2026-10-26).
- An assistant message with status `stopped` or `complete` is included with its text, except when that text is empty. In that case only its user message is kept: some providers reject an empty assistant message, and an empty one tells the model nothing.
- Earlier messages are passed in as plain records (role, text, status), so the function is tested without a database or a model.

**Rationale**: a pure function with a few explicit rules is easy to test and to read. The version label is recorded on each assistant message (FR-019). MS3 adds the date, the user's name and the summary (FR-AGT-005).

## R11. Third-party tracing

**Decision**: a new `Settings` field `langsmith_tracing: bool = False` (key `LANGSMITH_TRACING`) and `langsmith_api_key: SecretStr | None` (masked like every secret). A validator rejects `LANGSMITH_TRACING=true` unless `APP_ENV=development`, with the same kind of error as DEBUG in production. At startup, `apply_tracing_setting(settings)` in `app/llm/` writes the validated value to both environment names LangChain reads (`LANGSMITH_TRACING` and the older `LANGCHAIN_TRACING_V2`), before any model is built. That way a leftover `LANGCHAIN_TRACING_V2=true` cannot turn tracing on behind the setting's back. When tracing is on, startup logs a WARNING (FR-006).

**Rationale**: LangChain turns tracing on by itself whenever those environment variables say so, so a guard must set them, not just read them.

## R12. Tests

**Decision**:
- **Unit** (no database, no network): model configuration loading and every startup error; building each provider (constructing `ChatOllama`, `ChatOpenAI` or `ChatAnthropic` makes no network call); `FakeChatModel` scripts; retry and classification; `build_model_input`; request validation (8,000 accepted, 8,001 rejected, whitespace only rejected); `format_event`; the body-size middleware; the tracing guard; the layer rules (extended with the provider-import rule, R1).
- **Integration** (test database, `fake` provider): the integration `test_settings` fixture forces `llm_provider="fake"`, because the developer's `.env` says `ollama`.
  - Simple flows (event order and payloads, validation, not-found, duplicates, saved rows, error events) use the existing `TestClient`. It collects the whole stream before returning, which is fine when only the final result matters.
  - Timing and concurrency (stop mid-stream, a second send during a run, disconnect, two threads at once, `run_started` within 500 ms, under 150 ms per chunk) use async tests (`@pytest.mark.anyio`, the plugin that ships with FastAPI's `anyio` dependency, so no new package) and a small helper, `tests/helpers/asgi_stream.py`. The helper calls the ASGI app directly with its own `receive` and `send`, so each event arrives as it is sent and a test can simulate the client closing the connection. It sets `spec_version` 2.3 like Uvicorn, and the second disconnect guard (R5) is tested separately with 2.4.
  - Time limits are module constants (`RUN_TIME_LIMIT_SECONDS`, `RETRY_DELAYS_SECONDS`, `SAVE_INTERVAL_SECONDS`) that tests lower with `monkeypatch`, so the suite stays fast (SC-009).
  - Restart repair: insert a `streaming` message, call `repair_interrupted_messages(test_settings)`, and check the message is `error` with its text and that a new send to its thread is accepted. A unit test checks that `run()` calls the repair after the migrations and before Uvicorn, and returns 1 when the repair fails.
  - Log content: at INFO no line holds the message text, the prompt or the answer; at DEBUG they appear (SC-008).
- No test uses a real provider. BE-09 checks real answers by hand.

**Rationale**: the existing suite is synchronous and stays so. Only tests that need real timing become async, and they drive the real app (middleware included) rather than calling services directly.

**Alternatives considered**: `httpx.AsyncClient` with `ASGITransport` (also collects the whole body before returning, so it cannot test mid-stream behaviour); running a real Uvicorn server in tests (slower, and port handling inside the container).

## R13. Dependencies

**Decision**: add `langchain-core`, `langchain-ollama`, `langchain-openai`, `langchain-anthropic` and `pyyaml` to `requirements.txt`, pinned exactly to the latest stable releases at implementation time. No LangGraph yet (no agent loop until BE-16). No new dev dependency. Model names and prices for `openai` and `anthropic` in `models.yaml` are looked up from the providers' current documentation at implementation time (for Anthropic, through the `claude-api` reference), not written from memory. BE-09 checks that they answer.

**Rationale**: these are the provider packages the constitution names (LangChain chat models). Pinning matches feature 001.
