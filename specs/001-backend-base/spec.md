# Feature Specification: Backend Base

**Feature Branch**: `001-backend-base`

**Created**: 2026-10-23

**Status**: Approved (2026-10-24)

**Milestones**: BE-01, BE-02, BE-03 ([roadmap](../../docs/roadmap.md))

**Input**: User description: "Backend base. Milestones BE-01, BE-02 and BE-03 in docs/roadmap.md. The goal is a running, tested backend skeleton that every later feature builds on. It contains no chat logic yet. A developer can: (1) start the backend and a PostgreSQL database with one docker compose command, and see that the backend reports itself alive (/healthz) and ready (/readyz); ready is false while the database is unreachable; (2) run the automated test suite with one command, offline and free; (3) see structured JSON logs where every request has a request ID that is also returned in the X-Request-ID response header; LOG_LEVEL controls the detail: at INFO no message text is logged, at DEBUG everything is logged, and secrets are masked at every level; (4) find the first two tables (threads and messages) created by a repeatable database migration that runs when the backend starts; (5) configure everything through environment variables, listed in .env.example; a missing required value stops startup with a clear message. Out of scope: any chat endpoint, model provider, login, users, frontend. Follow the constitution, especially Principle IX and Principle III."

## Scope

**In scope**: the backend skeleton (configuration, liveness and readiness checks, security headers, origin policy), structured logging with request IDs and masking, the database service, versioned migrations, the `threads` and `messages` tables, a minimal `users` table with one built-in development user (so threads have a real owner), a one-command start and a one-command test run.

**Out of scope**: any chat or streaming endpoint, model providers, login, passwords, roles, email, budgets and sessions, the frontend, serving the single-page app, the client log endpoint, the development hot-reload override. These arrive in later milestones (BE-04 onward, FE-xx, X-01).

## Clarifications

### Session 2026-10-23

- Q: How is the thread owner stored before the full users table exists in MS2? → A: Create a minimal `users` table now (identifier, login identifier, display name, created time) with one built-in development user inserted by the migration. `threads.owner_id` is a required reference to a user. Passwords, roles, email, budgets and sessions come in MS2 (BE-10) with a new migration. BE-06 uses the development user as the owner. (FR-026)
- Q: Should the backend tests use a separate test database, so development data is never touched? → A: Yes. The test run creates its own test database on the same database server, applies the migrations to it, and never touches the development database. (FR-027)
- Q: If the backend runs in production mode with `LOG_LEVEL=DEBUG`, should it refuse to start or only log a warning? → A: Refuse. An `APP_ENV` setting (`development` or `production`, default `production`) sets the environment. In `production`, DEBUG stops startup with a clear message. In `development`, DEBUG starts with the warning. (FR-001, FR-010, FR-015)
- Q: Should successful health and readiness checks be logged at INFO like every other request, or only at DEBUG? → A: At INFO like every other request, as NFR-OBS-003 a says. No exception for health checks. (FR-013)
- Q: Should the backend refuse to start in production if the database password is still the placeholder from `.env.example`? → A: No check for now. The database port is published on the loopback address only (`127.0.0.1:5434`, FR-021), never to other computers, so a known password is accepted. Revisit when a production deployment is planned. (FR-002)

## User Scenarios & Testing *(mandatory)*

The "user" of this feature is the developer (the owner) and every later feature that builds on it.

### User Story 1 - Start the stack and see it is healthy (Priority: P1)

The developer copies `.env.example` to `.env`, runs one Compose command, and the database and the backend start in order. The backend reports itself alive and ready. If the database becomes unreachable, the backend still reports alive but no longer reports ready, and it reports ready again once the database is back.

**Why this priority**: nothing else can be built or demonstrated until the backend runs and its state can be checked. Container health checks and later features depend on it.

**Independent Test**: on a clean machine with Docker, run the start command, call the liveness and readiness checks, stop the database, call them again, start the database, call them again.

**Acceptance Scenarios**:

1. **Given** a `.env` copied from `.env.example` with no edits, **When** the developer runs `docker compose up --build`, **Then** the database starts first, the backend starts only after the database is healthy, and both are reported healthy.
2. **Given** the stack is running, **When** the developer calls `/healthz`, **Then** it returns a success status without touching the database.
3. **Given** the stack is running and the database is reachable, **When** the developer calls `/readyz`, **Then** it returns a success status.
4. **Given** the stack is running, **When** the database is stopped and the developer calls `/readyz`, **Then** it returns a not-ready status (service unavailable), while `/healthz` still returns success.
5. **Given** the database was stopped, **When** it is started again, **Then** `/readyz` returns success again without restarting the backend.
6. **Given** the stack is running, **When** the developer calls `/api/v1/healthz` or `/api/v1/readyz`, **Then** the result matches the unprefixed paths.

---

### User Story 2 - Configure through environment variables (Priority: P1)

The developer configures every setting through environment variables. `.env.example` lists every key with a comment and a safe default where one exists. If a required value is missing or invalid, the backend refuses to start and says which key is wrong.

**Why this priority**: configuration is read before anything else runs, and the no-secrets rule (Principle V) depends on it.

**Independent Test**: start the backend with each required key removed in turn and check that it exits with a message naming that key. Compare the keys read by the backend with the keys in `.env.example`.

**Acceptance Scenarios**:

1. **Given** a required key is missing, **When** the backend starts, **Then** it stops before serving any request and prints a message that names the missing key.
2. **Given** a key has an invalid value (for example `LOG_LEVEL=LOUD`), **When** the backend starts, **Then** it stops and the message names the key and the allowed values.
3. **Given** a secret value is set (for example the database password), **When** startup fails for any reason, **Then** the message does not contain the secret value.
4. **Given** the repository, **When** the developer checks git, **Then** `.env` is ignored and `.env.example` is committed and lists every key the backend reads.

---

### User Story 3 - Trace a request through structured logs (Priority: P2)

The developer reads the backend logs as one JSON object per line. Every request is logged with its method, route, status and duration, and carries a request ID. The same ID is returned in the `X-Request-ID` response header and in every error response body, so a visible error leads straight to its log lines. `LOG_LEVEL` controls the detail, and secrets are masked at every level.

**Why this priority**: every later feature logs through this, and the privacy rules (Principle III) must be in place before any message content exists.

**Independent Test**: send requests with and without an `X-Request-ID` header at `LOG_LEVEL=INFO` and `LOG_LEVEL=DEBUG`, with a password, token and cookie in the request, and inspect the response headers and the log output.

**Acceptance Scenarios**:

1. **Given** a request without an `X-Request-ID` header, **When** the backend responds, **Then** the response carries a newly generated `X-Request-ID` and the request's log line contains the same ID.
2. **Given** a request with a valid `X-Request-ID` header, **When** the backend responds, **Then** the response returns that same ID and the log line contains it.
3. **Given** `LOG_LEVEL=INFO`, **When** a request with a body is handled, **Then** the log contains method, route, status, duration and the body length, but not the body text.
4. **Given** `LOG_LEVEL=DEBUG` and `APP_ENV=development`, **When** a request with a body is handled, **Then** the log also contains the request and response detail, and the backend logged a warning at startup that DEBUG is on.
5. **Given** `LOG_LEVEL=DEBUG` and `APP_ENV=production`, **When** the backend starts, **Then** it stops before serving any request with a message that DEBUG is not allowed in production.
6. **Given** any log level, **When** a request carries a password field, an `Authorization` header, a cookie, a token or an API key, **Then** those values appear masked in every log line.
7. **Given** a request that causes an unexpected error, **When** the backend responds, **Then** the developer sees a generic error message with the request ID, and the log has the stack trace with the same request ID.

---

### User Story 4 - Database tables created by a repeatable migration (Priority: P2)

When the backend starts, it applies any pending database migrations. The first migration creates a minimal `users` table with one built-in development user, and the `threads` and `messages` tables. Every thread is owned by a user. Running the migration again changes nothing, and data survives restarts and rebuilds.

**Why this priority**: chat features (BE-06 onward) need these tables, and a repeatable migration path must exist before the first table does.

**Independent Test**: start the stack on an empty volume and list the tables; restart and rebuild and check that nothing is recreated or lost; delete a thread that has messages and check that its messages are gone too.

**Acceptance Scenarios**:

1. **Given** an empty database, **When** the backend starts, **Then** the migration creates `users`, `threads` and `messages`, inserts exactly one development user, and records the applied version.
2. **Given** migrations already applied, **When** the backend restarts, **Then** no migration runs again, existing rows are unchanged, and there is still exactly one development user.
3. **Given** rows in both tables, **When** the developer runs `docker compose down` and `docker compose up --build`, **Then** the rows are still there.
4. **Given** a thread with messages, **When** the thread is deleted, **Then** its messages are deleted with it, and a message cannot reference a thread that does not exist.
5. **Given** a thread, **When** two messages with the same client message ID are saved to it, **Then** the second is rejected.
6. **Given** the tables exist, **When** a thread is saved without an owner or with an owner that is not an existing user, **Then** it is rejected.
7. **Given** a migration fails, **When** the backend starts, **Then** it stops with a clear message and does not start serving requests.

---

### User Story 5 - Run the test suite with one command, offline and free (Priority: P3)

The developer runs the backend tests with one command. The tests need no internet access, no API key and no paid service.

**Why this priority**: the other stories are proven by these tests; it is listed last only because it has no value on its own.

**Independent Test**: disconnect from the internet, run the test command, and check that all tests pass.

**Acceptance Scenarios**:

1. **Given** the repository and Docker, **When** the developer runs `docker compose run --rm app pytest`, **Then** all tests run and pass.
2. **Given** no internet connection and no API keys set, **When** the tests run, **Then** they still pass.
3. **Given** logic that needs no database (configuration checks, masking, request ID handling), **When** it is tested, **Then** the test needs no database.
4. **Given** the development database holds threads and messages, **When** the test suite runs, **Then** those rows are unchanged afterwards.

### Edge Cases

- The incoming `X-Request-ID` is empty, too long (over 128 characters) or contains characters other than letters, digits, `-`, `_` and `.`: the backend ignores it and generates a new ID, so logs cannot be polluted through the header.
- The database is not reachable when the backend starts (for example started without Compose): the backend retries for a bounded time (default 30 seconds), then stops with a message that the database cannot be reached, without printing the connection password.
- The database goes down while the backend runs: `/readyz` returns not-ready within one check, `/healthz` still returns success, and the backend does not crash.
- A request to an unknown route: the response is a not-found error whose body contains the request ID, with the same security headers as any other response.
- A secret appears inside a nested field or a query string at DEBUG level: it is still masked.
- `LOG_LEVEL` is given in lower case (`debug`): it is accepted.
- A cross-origin request from an origin other than the configured one: the browser gets no `Access-Control-Allow-Origin` header for it, so it is blocked.

## Requirements *(mandatory)*

### Functional Requirements

**Configuration (BE-01)**

- **FR-001**: The backend MUST read all configuration from environment variables only, and MUST stop at startup with a message naming each missing or invalid required key. Secret values MUST NOT appear in that message. The environment is set by `APP_ENV`: `development` or `production`, default `production` when the key is absent. (NFR-DEP-008, NFR-SEC-012, NFR-OBS-001)
- **FR-002**: The repository MUST contain `.env.example` listing every key the backend reads, each with a one-line comment and a working default where a safe one exists. `.env` MUST be git-ignored. (NFR-DEP-008, NFR-SEC-012)

**Health and HTTP basics (BE-01)**

- **FR-003**: The backend MUST expose a liveness check at `/healthz` that succeeds whenever the process can answer, without contacting the database. (NFR-REL-005)
- **FR-004**: The backend MUST expose a readiness check at `/readyz` that succeeds only when the database is reachable, and returns a not-ready status otherwise. (NFR-REL-005)
- **FR-005**: Both checks MUST also answer under the `/api/v1` prefix. (NFR-REL-005, architecture.md section 6)
- **FR-006**: Every response MUST carry these security headers: Content-Security-Policy (including `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff` and a Referrer-Policy. (NFR-SEC-014)
- **FR-007**: Cross-origin requests MUST be allowed only from the single configured application origin, with credentials. (NFR-SEC-005)
- **FR-008**: The backend code MUST keep API, services (business rules) and data access code in separate areas, so later features can add to each without mixing them. (NFR-MNT-002)

**Logging and request IDs (BE-02)**

- **FR-009**: The backend MUST write logs to standard output as one JSON object per line with: timestamp in UTC, level, logger name, message, environment, application version and request ID, plus user ID, thread ID and run ID wherever they apply. (NFR-OBS-001, NFR-OBS-006)
- **FR-010**: When `APP_ENV` is `development`, the backend MUST also write a rotating log file (10 MB per file, 5 files), with a configurable retention period (default 14 days). (NFR-OBS-006)
- **FR-011**: The log level MUST be set by `LOG_LEVEL` (default `INFO`; allowed `DEBUG`, `INFO`, `WARNING`, `ERROR`, case-insensitive). (NFR-OBS-002)
- **FR-012**: The backend MUST accept a valid incoming `X-Request-ID`, generate one when it is absent or invalid, return it on every response, include it in every log line written while handling the request, and include it in every error response body. (NFR-OBS-004)
- **FR-013**: The backend MUST log every request with method, route, status and duration, at INFO, including `/healthz` and `/readyz` requests. (NFR-OBS-003 a)
- **FR-014**: At `INFO` and above, logs MUST NOT contain request or response bodies or any message text, and MUST record lengths instead. At `DEBUG` they MUST also record full request and response detail; bodies over 64 KB are truncated. (NFR-OBS-005, NFR-PRV-002)
- **FR-015**: When `LOG_LEVEL` is `DEBUG` and `APP_ENV` is `development`, the backend MUST log a warning at startup that content logging is on and is for development only. When `LOG_LEVEL` is `DEBUG` and `APP_ENV` is `production`, the backend MUST stop at startup with a message that DEBUG is not allowed in production. (NFR-OBS-005, Principle III)
- **FR-016**: At every level, a masking step MUST replace passwords, tokens, cookies, invite links, API keys and the `Authorization`, `Cookie` and `Set-Cookie` header values with a fixed mask before a log line is written, including inside nested fields and query strings. (NFR-OBS-005, NFR-PRV-002)
- **FR-017**: An unhandled error MUST be logged at `ERROR` with its stack trace and request ID. The response MUST show only a generic message and the request ID. (NFR-OBS-007)
- **FR-018**: The backend MUST provide a dedicated `security` logger so security events added in later features can be filtered or routed separately. (NFR-OBS-010)

**Database and Compose (BE-03)**

- **FR-019**: One `docker-compose.yml` MUST define a database service and a backend service, started together with `docker compose up --build`. (NFR-DEP-001, NFR-TST-004)
- **FR-020**: The backend service MUST start only after the database service passes its health check. (NFR-DEP-005)
- **FR-021**: The database MUST NOT be reachable from other computers. It is reachable on the private Compose network, and it publishes one port on the loopback address of the host only (`127.0.0.1:5434`, for local tools such as pgAdmin). (NFR-DEP-002)
- **FR-022**: Database data MUST persist in a named volume across restarts and rebuilds. (NFR-DEP-007)
- **FR-023**: Database changes MUST be made only through versioned migrations, applied automatically when the backend starts, repeatable and without data loss. If a migration fails, the backend MUST stop with a clear message. (NFR-REL-002, NFR-DEP-006)
- **FR-024**: The first migration MUST create the `users`, `threads` and `messages` tables described under Key Entities. (NFR-DEP-006, BR-006)
- **FR-025**: The tables MUST enforce referential integrity: a message belongs to exactly one existing thread, deleting a thread deletes its messages, and a client message ID is unique within a thread. (NFR-REL-006, prepares FR-CHT-010)
- **FR-026**: Every thread MUST have an owner: a required reference to an existing user. The `users` table in this feature is minimal (identifier, login identifier, display name, created time), and the login identifier is unique regardless of letter case. The first migration MUST insert exactly one built-in development user, and running migrations again MUST NOT add a second one. (NFR-REL-006, prepares NFR-SEC-008)

**Tests**

- **FR-027**: The backend test suite MUST run with one command, without internet access, API keys or paid services. Logic that needs no database MUST be tested without one. Tests that need a database MUST use a separate test database on the same database server, created by the test run with the migrations applied, and MUST NOT read or change the development database. (NFR-TST-001, NFR-MNT-001)
- **FR-028**: Every functional requirement in this spec MUST be covered by at least one automated test or a documented manual check. (NFR-MNT-001)

### Key Entities

Columns follow [architecture.md section 5](../../docs/architecture.md). Later features add columns through new migrations.

- **User** (minimal): an account that owns threads. Attributes in this feature: identifier, login identifier (unique regardless of letter case), display name, created time. Has many threads. Exactly one row exists after this feature: the built-in development user. Passwords, role, status, email, daily budget, invite tokens and sessions arrive in MS2 (BE-10), through a new migration that extends this table rather than replacing it.
- **Thread**: one conversation. Attributes: identifier, owner (required, an existing user), title, title source (generated or user), created time, last activity time. Has many messages.
- **Message**: one chat message in a thread. Attributes: identifier, thread, role (user or assistant), text, status (`streaming`, `complete`, `stopped`, `error`, see FR-CHT-011), client message ID (unique within its thread, see FR-CHT-010), thinking text, prompt version, model, created time.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a clean checkout with Docker installed, the developer reaches a ready backend with two steps (copy `.env.example`, run one command) and no other edits, in under 5 minutes excluding image downloads.
- **SC-002**: After the database stops, the readiness check reports not-ready within 10 seconds, and reports ready again within 10 seconds of the database coming back, with no backend restart.
- **SC-003**: 100% of responses, including errors and not-found, carry a request ID, and searching the logs for that ID finds every log line of that request.
- **SC-004**: In automated tests that send known secret values at every log level, 0 of those values appear in the log output.
- **SC-005**: At `INFO`, 0 log lines contain a request or response body; at `DEBUG`, the same request's body is present (masked where needed).
- **SC-006**: Removing any single required configuration key stops startup, and the message names that key in 100% of cases.
- **SC-007**: Starting the stack twice and rebuilding once leaves the schema version and all existing rows unchanged.
- **SC-008**: The full backend test suite passes with the network disconnected, at no cost, in under 2 minutes on the developer laptop.

## Assumptions

- The backend container in this feature serves the API only. Serving the Angular build from the same container and the first-admin command are delivered by X-01 and later milestones (NFR-DEP-003, 012). Running the container as a non-root user and container log rotation (NFR-DEP-009, 012) formally belong to X-01 but are included here early, because each is a few lines in the Dockerfile and Compose file.
- Free-text invite URLs (for example an invite link inside a log message) are masked once their format exists. BE-13, which creates invite links, adds that masking rule and its test. Until then, keys named `invite` and `token` query values are already masked (FR-016).
- `.env.example` sets `APP_ENV=development` and `LOG_LEVEL=INFO` for local use, so a copied `.env` works with no edits. The built-in default of `production` applies only when the key is absent, so a deployment that forgets the key gets the safer behaviour.
- `.env.example` contains a working database password so a copied `.env` starts with no edits. The backend does not check whether it was changed, because the database is reachable only on the private Compose network and on this PC's loopback address (`127.0.0.1:5434`, FR-021). A check is revisited when a production deployment is planned (architecture.md section 11).
- The test database lives on the local Compose database server, so database tests are still offline and free.
- Readiness checks only database reachability. Migrations always finish before the backend accepts requests, so "migrated" is implied by "serving".
- A bounded startup wait for the database (default 30 seconds) is used outside Compose; inside Compose the health-check ordering makes it rarely needed.
- Health-check request lines add volume (Compose checks readiness every few seconds). This is accepted; the log rotation limits in FR-010 and NFR-DEP-012 bound the disk use.
- Valid incoming request IDs are at most 128 characters of letters, digits, `-`, `_` and `.`.
- The security headers use a strict default policy suited to an API; X-01 will adjust Content-Security-Policy when the backend also serves the Angular build.
- The built-in development user has a fixed, documented identifier and login identifier (for example `dev`), so later features and tests can refer to it. It cannot log in, because login does not exist yet.
- BE-06 saves every new thread with the development user as its owner. BE-12 replaces it with the logged-in user.
- What happens to a user's threads when the user is deleted is decided in MS2, when deleting users becomes possible (NFR-PRV-003). Nothing in this feature deletes users.
- Log event categories other than requests (authentication, admin actions, agent runs, compaction, title generation; NFR-OBS-003 b to f) are added by the features that create those events.
