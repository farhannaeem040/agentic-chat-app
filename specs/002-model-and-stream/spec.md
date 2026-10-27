# Feature Specification: Model and Stream

**Feature Branch**: `002-model-and-stream`

**Created**: 2026-10-25

**Status**: Draft

**Milestones**: BE-04, BE-05, BE-06, BE-07 ([roadmap](../../docs/roadmap.md))

**Input**: User description: "Model and stream: milestones BE-04 to BE-07 in docs/roadmap.md. A backend that picks the model provider from configuration (ollama with qwen3.5:4b by default, plus a fake provider for tests), streams a reply on POST /api/v1/chat/stream, saves the thread and messages for the development user, and lets the caller stop a run (one run per thread). No login, no frontend, no tools. Follow Principle X on every route."

## Scope

**In scope**: choosing the model provider and model from configuration (`LLM_PROVIDER` and a model configuration file), a scripted `fake` provider for tests, the streamed chat endpoint and its event contract, saving threads and messages for the built-in development user (from feature 001), duplicate protection by client message ID, stopping a run, the one-active-run-per-thread rule, handling a dropped connection and a backend restart mid-run, run logging, and Principle X documentation on every new route.

**Out of scope**: login and sessions (MS2), the threads list and thread endpoints (BE-15), the frontend (FE-xx), tools and the agent loop (BE-16), thinking events and saved thinking (BE-17), usage recording, budgets and rate limits (BE-18), title generation, regenerate and edit (BE-19), compaction (MS4), the client log endpoint (BE-08), serving the Angular build (X-01), and checking a real answer through each provider (BE-09).

## Clarifications

### Session 2026-10-26

- Q: If a send repeats a client message ID whose first run has already ended, what should the backend do? → A: Reject with an HTTP 409 duplicate error (its own `code`, separate from "reply already running") that carries the existing thread ID and user message ID; no stream opens and no run starts.
- Q: When an assistant reply ended with status `error`, should the user message it answered still be sent to the model on later turns? → A: No. Both the failed assistant message and its user message are left out of the model input (they stay saved); Retry sends the text again as a new message.

## User Scenarios & Testing *(mandatory)*

The "user" of this feature is the developer (the owner) calling the API with `curl` or a test, and the later chat page (FE-04, FE-05) that builds on the same contract. Every request acts as the built-in development user.

### User Story 1 - Choose the model by configuration (Priority: P1)

The developer sets `LLM_PROVIDER` in `.env` to `fake`, `ollama`, `openai` or `anthropic`, and the backend uses that provider and the model names given for it in the model configuration file. Changing provider or model needs no code change. The default is `ollama` with `qwen3.5:4b`. The `fake` provider streams a scripted reply with no network, no key and no cost.

**Why this priority**: every other story needs a model to stream from, and the tests need the `fake` one (Principle II).

**Independent Test**: start the backend once with each provider value and check which provider and model it reports at startup; with `fake`, ask for a reply directly (no HTTP) and check the scripted chunks arrive in order.

**Acceptance Scenarios**:

1. **Given** `LLM_PROVIDER=fake`, **When** a reply is requested, **Then** the scripted chunks arrive in order, with no network call and no key set.
2. **Given** `LLM_PROVIDER=ollama` and the default model configuration, **When** the backend starts, **Then** it builds the `ollama` model `qwen3.5:4b` for the `main` role, with no code change, and logs the provider and model name at INFO.
3. **Given** `LLM_PROVIDER` names a provider that is not in the model configuration file, **When** the backend starts, **Then** it stops with a message naming the key and the allowed values.
4. **Given** `LLM_PROVIDER=openai` or `anthropic` and that provider's API key variable is empty, **When** the backend starts, **Then** it stops with a message naming the missing key, and the message never contains a key value.
5. **Given** a new model name in the model configuration file for the selected provider, **When** the backend restarts, **Then** that model is used, with no code change.
6. **Given** any provider, **When** the backend starts, **Then** third-party tracing is off unless explicitly enabled in a development environment.

---

### User Story 2 - Stream a reply (Priority: P1)

The developer posts a message to `POST /api/v1/chat/stream` and receives one event stream: `run_started` with the run, thread and message IDs, then `text_delta` events as the answer grows, then `done` with the final status. Invalid input is rejected before the stream opens. A model failure after the stream opens arrives as an `error` event with a category, followed by the end of the stream.

**Why this priority**: this is the core behavior of the phase: a person types and watches the answer appear (MS1 goal).

**Independent Test**: with `fake`, call the endpoint with `curl -N` and check the event order and payloads; send a message of 8,001 characters and check it is rejected; set the fake script to fail and check the `error` event.

**Acceptance Scenarios**:

1. **Given** the `fake` provider, **When** the developer posts a valid message with no thread ID, **Then** the stream sends `run_started`, one or more `text_delta` events whose text joins to the scripted reply, and `done` with status `complete`, in that order.
2. **Given** a message of more than 8,000 characters, or empty or only whitespace, **When** it is posted, **Then** the request is rejected with a validation error before any stream opens, and nothing is saved.
3. **Given** a request body larger than 256 KB, **When** it is posted, **Then** it is rejected as too large and nothing is saved.
4. **Given** a fake script that fails after some chunks, **When** the message is posted, **Then** the stream sends `run_started`, the chunks before the failure, then one `error` event with a category, a user-safe message and the request ID, and then ends.
5. **Given** the provider cannot be reached (for example Ollama is not running), **When** a message is posted, **Then** the stream sends `run_started` and then an `error` event with the model error category, and the backend keeps serving other requests.
6. **Given** a run that is still producing text after 120 seconds, **When** the limit is reached, **Then** the run is ended, the stream sends an `error` event with the timeout category, and the partial text is kept.
7. **Given** any stream, **When** it is sent, **Then** its response headers tell intermediaries not to buffer it, and each event is sent as soon as it is produced.
8. **Given** an existing thread ID owned by the development user, **When** a message is posted to it, **Then** the model receives the earlier messages of that thread in order before the new one, leaving out any turn whose assistant reply ended with status `error` (both its user and assistant message).

---

### User Story 3 - Save the thread and messages (Priority: P2)

Every send is saved. A send with no thread ID creates a new thread owned by the development user. The user message and the assistant message are saved before the stream opens; the assistant message starts as `streaming`, its text is saved as it grows, and it ends as `complete`, `stopped` or `error`. Sending the same client message ID again never creates a second message or a second thread.

**Why this priority**: without saving, a reply is lost on refresh and a retried send would duplicate messages. It builds on Story 2.

**Independent Test**: after a stream, read the database and check the thread, the user message and the assistant message with status `complete`; send the same client message ID twice and count the messages.

**Acceptance Scenarios**:

1. **Given** no thread ID, **When** a message is sent and the stream completes, **Then** one new thread exists owned by the development user, with the user message (status `complete`, the given client message ID) and the assistant message (status `complete`, the model name and prompt version recorded), and the thread's last activity time is updated.
2. **Given** a run in progress, **When** the database is read during the stream, **Then** the assistant message has status `streaming` and its saved text is a prefix of the text streamed so far.
3. **Given** a thread ID that does not exist or is not owned by the development user, **When** a message is posted to it, **Then** the response is not-found and nothing is saved.
4. **Given** a client message ID that was already used by this user and whose run has ended, **When** the same message is sent again, **Then** the response is a duplicate conflict error carrying the existing thread ID and user message ID, no stream opens, and no second user message, run or thread is created (FR-020).
5. **Given** a request without a client message ID or with one that is not a valid identifier, **When** it is posted, **Then** it is rejected with a validation error.

---

### User Story 4 - Stop a run and keep run rules (Priority: P2)

The developer stops a running reply with `POST /api/v1/threads/{id}/stop`. The stream then ends with `done` and status `stopped`, and the partial text is kept. A thread runs at most one reply at a time: a second send during a run is rejected with a clear message. If the caller closes the connection mid-run, the run is cancelled and its partial text is kept with status `error`. If the backend restarts mid-run, the interrupted message is marked `error` with its partial text, and the thread accepts new messages.

**Why this priority**: stop and the run rules complete the MS1 behavior and protect saved data, but they need Stories 2 and 3 first.

**Independent Test**: with a slow fake script, start a stream, call stop, and check the final event and the saved message; start a stream and send a second message to the same thread; close the client mid-stream and check the saved message.

**Acceptance Scenarios**:

1. **Given** a run in progress, **When** the developer calls stop for its thread, **Then** within 1 second the stream sends `done` with status `stopped` and ends, and the assistant message is saved with status `stopped` and all text streamed before the stop.
2. **Given** a thread with no active run, **When** stop is called for it, **Then** it succeeds and changes nothing.
3. **Given** a thread ID that does not exist or is not owned by the development user, **When** stop is called, **Then** the response is not-found.
4. **Given** a run in progress on a thread, **When** a second message is posted to the same thread, **Then** it is rejected with a conflict error that says a reply is already running, nothing new is saved, and the first run continues unaffected.
5. **Given** a run in progress, **When** the caller closes the connection, **Then** the run is cancelled within 2 seconds, the provider call is stopped, and the assistant message is saved with status `error` and the partial text.
6. **Given** the backend stopped while an assistant message had status `streaming`, **When** the backend starts again, **Then** that message has status `error` with its saved partial text, and a new message to that thread is accepted.
7. **Given** runs on two different threads, **When** both stream at the same time, **Then** neither blocks or affects the other.

### Edge Cases

- Stop arrives just as the run completes normally: exactly one final status is saved and sent (`complete` or `stopped`), never both, and the stop call still succeeds.
- The model returns an empty answer: the run ends `complete` with empty text and a `done` event; no error.
- The provider fails before any text arrives with a transient error (for example a connection reset or a provider "busy" reply): the call is retried at most twice with backoff before an `error` event is sent. Once any text has been streamed, no retry happens, so the answer is never repeated.
- The provider reports a rate limit: the `error` event uses the rate-limit category, distinct from the general model error.
- The same client message ID arrives while its first run is still active: it is rejected with the same conflict error as any second send during a run, and nothing is saved.
- The same client message ID is reused for a message in a different thread: still a duplicate (unique per user), so a retried first message cannot create a second thread.
- A message of exactly 8,000 characters is accepted; 8,001 is rejected. Characters are counted as Unicode code points, not as bytes; an emoji built from several code points (for example a family emoji) counts as several.
- The database becomes unreachable mid-run: the stream sends an `error` event and ends; the backend does not crash, and the restart rule (Story 4, scenario 6) repairs any message left as `streaming`.
- An unexpected server error during a run: the stream sends an `error` event with the internal category and the request ID; the stack trace is logged with the same request ID and run ID.
- The caller sends `X-Request-ID`: the same ID appears in the response header, in every log line of the run, and in any `error` event.

## Requirements *(mandatory)*

### Functional Requirements

**Model provider by configuration (BE-04)**

- **FR-001**: The backend MUST choose the provider from `LLM_PROVIDER` (allowed: `fake`, `ollama`, `openai`, `anthropic`; case-insensitive; default `ollama`) and read each provider's settings from one model configuration file in the repository: model names for the `main` and `small` roles, API key variable name, optional base URL, context window, output limit, prices, and whether it returns reasoning. Changing provider or model MUST need no code change. (FR-AGT-006, FR-AGT-007)
- **FR-002**: The default configuration MUST set the `ollama` provider to `qwen3.5:4b` for both roles, with a base URL that reaches Ollama on the developer's PC from inside Docker, and the URL MUST be overridable by an environment variable. (FR-AGT-007)
- **FR-003**: The backend MUST stop at startup with a clear message when `LLM_PROVIDER` is not a configured provider, when the configuration file is missing or invalid, or when the selected provider needs an API key and its variable is empty. The message MUST name the key or entry and MUST NOT contain secret values. Startup MUST NOT contact the provider. (FR-AGT-007, NFR-SEC-012)
- **FR-004**: Provider-specific code MUST live in one model-access area. Everything else (stream, saving, run rules) MUST work the same for every provider. (FR-AGT-007, Principle II)
- **FR-005**: The `fake` provider MUST stream a scripted reply with no network call, no key and no cost. Tests MUST be able to choose a script, including the chunks, a delay between chunks, and a failure at a chosen point (transient, rate limit or general), so that stop, timeout, retry and errors are testable. Automated tests MUST use it by default. (FR-AGT-009, NFR-TST-001)
- **FR-006**: Third-party tracing (such as LangSmith) MUST be off by default and MUST be enabled only when explicitly configured with `APP_ENV=development`. (NFR-PRV-005)
- **FR-007**: Every new configuration key MUST be added to `.env.example` with a one-line comment and a working default where a safe one exists. (NFR-DEP-008)

**Stream endpoint (BE-05)**

- **FR-008**: `POST /api/v1/chat/stream` MUST accept a message text, a client message ID and an optional thread ID, and MUST answer with one event stream per turn. (FR-CHT-002)
- **FR-009**: The stream MUST use the event names in FR-CHT-003. This feature MUST emit `run_started` (run, thread, user message and assistant message IDs), `text_delta` (a fragment of the answer), `done` (final status: `complete` or `stopped`) and `error` (a category, a user-safe message and the request ID). Every stream that the client reads to the end MUST end with exactly one `done` or one `error` event; a stream the client closes early gets no further events (FR-023). The other event names are reserved for later features. (FR-CHT-003)
- **FR-010**: The `error` event category MUST come from a fixed list that distinguishes at least a model error, a provider rate limit, a run timeout and an internal error. The message MUST NOT contain provider details, keys or stack traces. (FR-CHT-013, NFR-OBS-007)
- **FR-011**: Message text MUST be at most 8,000 characters, counted as Unicode code points, and MUST contain at least one character that is not whitespace. The text is saved as sent, not trimmed. The request body MUST NOT exceed 256 KB. Invalid requests MUST be rejected with the shared error shape before any stream opens and before anything is saved. (FR-CHT-001, NFR-SEC-011)
- **FR-012**: Errors found before the stream opens (validation, too large, not-found, run already active, duplicate) MUST be returned as normal HTTP errors in the shared error shape. Errors after the stream opens MUST be sent as an `error` event. (FR-CHT-013, architecture.md section 6)
- **FR-013**: The stream MUST be sent unbuffered, with headers that stop intermediaries from buffering or caching it. (NFR-DEP-004)
- **FR-014**: `run_started` MUST be sent within 500 ms (p95) of receiving the request, and the backend MUST add no more than 150 ms (p95) between receiving a model chunk and sending the matching `text_delta`. (NFR-PRF-001, NFR-PRF-002)
- **FR-015**: Every provider call MUST have a timeout, and a run MUST end after 120 seconds with a timeout `error` event, keeping the partial text. A transient provider error before the first chunk MUST be retried at most twice with backoff; after the first chunk there MUST be no retry. (NFR-REL-004)
- **FR-016**: The model input MUST be built from our own tables on every turn: a versioned system prompt, then the earlier messages of the thread in order, then the new user message. An assistant message with status `error` and the user message it answered MUST both be left out of the model input (they stay saved), so a Retry, which sends the text again as a new message, never shows the model the same question twice. Assistant messages with status `stopped` are included with their partial text. No framework-held conversation memory is used. (BR-006, Principle VI)

**Saving threads and messages (BE-06)**

- **FR-017**: A send without a thread ID MUST create a new thread owned by the development user. A send with a thread ID MUST continue that thread only if it is owned by the development user; otherwise the response MUST be not-found. Every thread and message query MUST be scoped to the owner. (FR-CHT-010, NFR-SEC-008, Principle IV)
- **FR-018**: Before the stream opens, the backend MUST save the user message (status `complete`, with its client message ID) and an assistant message with status `streaming`, and MUST update the thread's last activity time. (FR-CHT-011)
- **FR-019**: The assistant message text MUST be saved incrementally while streaming, at least every 2 seconds while text is arriving, and in full when the run ends. Its final status MUST be `complete`, `stopped` or `error`, and it MUST record the model name and the prompt version. (FR-CHT-011, NFR-REL-001)
- **FR-020**: A client message ID MUST be unique per user. A send whose client message ID was already used MUST NOT create a second message or thread. Once the first run for that ID has ended (any final status), the send MUST be rejected before any stream opens with a duplicate conflict error (its own error `code`, separate from "reply already running") whose details carry the existing thread ID and user message ID; no run starts. While the first run is still active, the "reply already running" conflict (FR-022) applies instead. Retrying a failed reply is not a resend of the same ID. (FR-CHT-010)

**Stop and run rules (BE-07)**

- **FR-021**: `POST /api/v1/threads/{id}/stop` MUST cancel the thread's active run, stop the provider call, save the partial text with status `stopped`, and end the stream with `done` and status `stopped`, within 1 second. With no active run it MUST succeed and change nothing. An unknown or not-owned thread MUST return not-found. (FR-CHT-004)
- **FR-022**: A thread MUST have at most one active run. A send to a thread with an active run MUST be rejected with a conflict error that says a reply is already running, and MUST save nothing. Runs on different threads MUST NOT block each other. (FR-CHT-009, BR-005)
- **FR-023**: When the caller's connection drops during a run, the backend MUST cancel the run and the provider call within 2 seconds and save the partial text with status `error`. (FR-CHT-014)
- **FR-024**: At startup, every assistant message still in status `streaming` MUST be set to `error`, keeping its saved text, so an interrupted run never blocks its thread. (NFR-REL-001)
- **FR-025**: Exactly one final status MUST be saved and sent per run, even when stop, a dropped connection, a timeout and normal completion happen at nearly the same time. (FR-CHT-004, FR-CHT-011)

**Logging and documentation**

- **FR-026**: Each run MUST be logged at INFO when it starts and when it ends, with run, thread and request IDs, provider, model, final status, duration, chunk count and text lengths, and each model call with latency and retry count. At INFO no message text, prompt or model output is logged; at DEBUG the prompt and the answer are also logged. (NFR-OBS-003 d, NFR-OBS-005, Principle III)
- **FR-027**: Every new route handler MUST follow Principle X: a docstring with the requirement IDs, a numbered Workflow, every Returns status, a sample request, and sample responses for success and error. For the stream route the sample success response MUST show the event lines. (Principle X, owner instruction; constitution v1.1.0 pending)
- **FR-028**: The event stream contract (event names, payloads, order and the single final event) MUST be covered by automated tests using the `fake` provider, and every functional requirement in this spec MUST be covered by at least one automated test or a documented manual check. (NFR-TST-002, NFR-MNT-001)

### Key Entities

Tables from feature 001 ([data-model](../001-backend-base/data-model.md)); this feature adds no new table. A schema change for FR-020 (client message ID unique per user, not only per thread) is decided in the plan.

- **Thread**: one conversation, owned by the development user in this feature. Created on the first send; its last activity time moves with each send. The title stays empty until BE-19.
- **Message**: a user or assistant message in a thread. The user message carries the client message ID. The assistant message moves `streaming` → `complete`, `stopped` or `error`, and records model name and prompt version. Thinking text stays empty until BE-17.
- **Run** (not saved): one assistant reply in progress for one thread, with its own ID used in events and logs. At most one per thread. It ends with exactly one final status.
- **Provider configuration**: one entry per provider in the model configuration file (role model names, key variable, base URL, context window, output limit, prices, reasoning flag). Selected by `LLM_PROVIDER`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Switching between `fake` and `ollama` (and to `openai` or `anthropic` when a key is set) takes one `.env` change and a restart, with 0 code changes.
- **SC-002**: With `fake`, a `curl` call shows `run_started`, `text_delta` events and `done` in that order, and the first event arrives within 500 ms in 95% of 100 test sends.
- **SC-003**: In 100% of automated stream tests that read the stream to the end, every stream ends with exactly one `done` or one `error` event.
- **SC-004**: After a completed stream, the thread and both messages are in the database in 100% of cases; sending the same client message ID 10 times leaves exactly one user message.
- **SC-005**: Stop ends the stream within 1 second, and the saved text equals the text the caller received before the stop.
- **SC-006**: A second send to a running thread is rejected in 100% of attempts, and the first run still completes normally.
- **SC-007**: After a dropped connection or a backend restart mid-run, no assistant message stays in status `streaming`, and the partial text is kept.
- **SC-008**: In automated tests at INFO, 0 log lines contain the message text, the prompt or the model output; at DEBUG they do, with secrets still masked.
- **SC-009**: The full backend test suite still passes offline and free with `fake`, in under 2 minutes.

## Assumptions

- All requests act as the built-in development user from feature 001 (`DEV_USER_ID`). BE-12 replaces it with the logged-in user; queries already take the user ID so that change is small.
- One backend process runs (one `app` container, up to 10 concurrent runs, ASM-002), so tracking active runs inside the process is enough. Restart repair (FR-024) covers what a process loses when it stops.
- Thinking is not part of this feature. The `ollama` entry turns reasoning off for `qwen3.5:4b`, so the answer starts streaming without a long silent thinking phase. `thinking_delta` events, saved thinking text, and the fake provider's scripted thinking and tool calls (the rest of FR-AGT-009) arrive with BE-16 and BE-17. Whether each provider returns reasoning (ASM-001) is checked in BE-09.
- `title`, `usage`, `tool_start`, `tool_end` and `compacted` events are defined by FR-CHT-003 but are not emitted until their features (BE-19, BE-18, BE-16, MS4).
- The system prompt is a short, versioned text file with a fixed version label recorded on each assistant message. Adding the date, the user's name and the thread summary (FR-AGT-005) comes in MS3.
- The whole thread history is sent to the model. Compaction (MS4) limits it later; until then a very long thread may fail with a model error, which is accepted.
- Earlier assistant messages with status `stopped` are sent to the model with their partial text (FR-016).
- Model names for `openai` and `anthropic` are set in the configuration file so those providers can be built, but answering through them is checked in BE-09.
- Ollama runs on the developer's PC, outside Docker, and is reached from the container through the host address. If it is not running, sends fail with a model error event; readiness (`/readyz`) does not check the model.
- The client message ID is a UUID generated by the caller and is required on every send.
- `stop` is idempotent so a caller can always call it safely, even in a race with normal completion.
- Error `code` values for the new HTTP errors (for example conflict for an active run) and the exact event payloads are fixed in this feature's `contracts/`, which also replaces the "003" reference in architecture.md section 11.
- Principle X is an owner instruction recorded as constitution v1.1.0, and the constitution file is still v1.0.0 (see [status](../../docs/status.md)). This spec follows the docstring pattern already used in `backend/app/api/health.py`.
