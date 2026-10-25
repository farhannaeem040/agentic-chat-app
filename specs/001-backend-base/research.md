# Research: Backend Base

Each entry: decision, rationale, alternatives considered. All "NEEDS CLARIFICATION" items from the Technical Context are resolved here; none remain.

**Amendment 2026-10-24**: the owner chose a layered structure with an ORM. R1 to R4 and R8 were rewritten: SQLAlchemy 2.0 and Alembic replace psycopg plain SQL and the home-made migration runner. The earlier choice is kept under "Alternatives considered".

## R1. Backend layout and layers

**Decision**: `backend/app/` with:
- `api/`: FastAPI routes only (like controllers). No logic, no database access.
- `services/`: business rules as plain async functions. Created in BE-06 with the first rule, not now.
- `db/`: SQLAlchemy models, engine and sessions, migrations runner and (from BE-06) small query functions. The only place that builds queries.
- `core/`: cross-cutting code that belongs to no layer: config, logging, masking, middleware, errors.

Calls go one way: `api → services → db`. The single exception is the readiness ping (`api/health.py` → `db.session.ping_database()`), because it is operational and has no business rule. A unit test checks the imports so the rules hold (plan, Layer Rules).

**Rationale**: This is the controller → service → data layering a C# developer already reads fluently, and it satisfies NFR-MNT-002 (FR-008). Each layer is a folder of functions, not a set of interfaces and classes, so there is no indirection beyond the layering itself. Creating `services/` only when it has content keeps Principle IX.

**Alternatives considered**:
- Routes calling query functions directly, rules in a `domain/` folder (the first plan): fewer hops, but the owner prefers the explicit services layer, and it gives rules a fixed home.
- Clean-architecture layout with interfaces per repository: adds indirection with nothing behind it.
- Creating `services/health.py` now so readiness also goes through a service: a one-line pass-through, which is an empty layer.

## R2. ORM: SQLAlchemy 2.0

**Decision**: SQLAlchemy 2.0 with the psycopg 3 driver.
- **Models** in `db/models.py`: `class Base(DeclarativeBase)` and typed classes `User`, `Thread`, `Message` using `Mapped[...]` and `mapped_column(...)`. Constraints (`CheckConstraint`, unique constraints, the case-insensitive index) are declared on the models in `__table_args__`, so the model is the full description of the table.
- **Relationships**: only `Thread.owner`, `Thread.messages` and `Message.thread`, all with `lazy="raise"`. Accessing an unloaded relationship throws; loading is explicit with `selectinload(...)` (like `.Include()`). `Thread.messages` uses `passive_deletes=True` so the database's `ON DELETE CASCADE` does the delete.
- **Engine and sessions** in `db/session.py`:
  - `init_engine(settings)` at app startup (in the FastAPI lifespan) creates one `AsyncEngine` (`postgresql+psycopg://...`, `pool_pre_ping=True`, connect timeout 2 s) and one `async_sessionmaker(engine, expire_on_commit=False)`. `dispose_engine()` at shutdown. Like registering a `DbContext` factory once.
  - `new_session()` returns an `AsyncSession` used as `async with new_session() as session:`. The service that opens it calls `await session.commit()`. No repository classes, no unit-of-work wrapper; the session is the unit of work.
  - `ping_database()` runs `SELECT 1` with a 2-second timeout and returns `True` or `False` (for `/readyz`).
  - `wait_for_database(settings)` is synchronous: it retries a plain connection every second until `DB_STARTUP_WAIT_SECONDS`, used once by `__main__.py`.
- **Query functions** (from BE-06) live in `db/` modules such as `db/threads.py`: `async def get_thread(session: AsyncSession, user_id: UUID, thread_id: UUID) -> Thread | None`. Every function on user-owned data takes the user ID and filters by it (Principle IV); another user's row returns `None`, just like a missing one.
- **Primary keys** are generated in Python (`default=uuid.uuid4`), so a new object has its ID before it is saved, like `Guid.NewGuid()` in an EF entity constructor.

**Rationale**: SQLAlchemy is the standard Python ORM and the closest match to EF Core: entity classes, a session that tracks changes, LINQ-like `select(...)` queries, explicit loading. Version 2.0's typed `Mapped[...]` style is readable and checked by mypy without plugins. `lazy="raise"` and `expire_on_commit=False` remove the two behaviours that surprise people most (hidden queries, and objects that reload after commit), which matters more under `async`, where a hidden query is an error. One driver (psycopg 3) serves the async app and the sync migration and test code.

**Alternatives considered**:
- psycopg with plain SQL (the first plan, like Dapper): fewer concepts, but the owner chose the ORM for familiarity and typed models.
- SQLModel: SQLAlchemy plus Pydantic in one class. Mixes API shapes with table shapes, and its docs lag SQLAlchemy 2.0.
- asyncpg driver: fast, but async-only, so migrations and tests would need a second driver.
- A FastAPI `Depends(get_session)` session per request: the route would hold the session, which breaks "API never touches the database". Services open their own session instead.

## R3. Migrations: Alembic

**Decision**: Alembic, set up in its simplest form.
- `backend/alembic.ini`: only `script_location = migrations` and `file_template = %%(rev)s_%%(slug)s`. No database URL (Principle V) and no logging sections, so it never replaces our JSON logging.
- `migrations/env.py`: the short synchronous version. It builds the URL from `Settings`, sets `target_metadata = Base.metadata`, and runs migrations in one transaction (PostgreSQL runs DDL inside transactions, so a failure leaves nothing half-applied).
- Revision IDs are readable, chosen with `--rev-id`: `0001`, `0002`, ... Alembic records the current one in its `alembic_version` table.
- `0001_initial.py` creates `users`, `threads` and `messages` and inserts the development user (data-model.md).
- Workflow for a new migration (like `dotnet ef migrations add`): change the models, run `alembic revision --autogenerate --rev-id 0002 -m "short name"` in a container with `backend/` mounted, then read and fix the generated file. Autogenerate does not detect everything (for example changes to `CHECK` constraints or expression indexes), so review is mandatory.
- `db/migrate.py`: `run_migrations(settings)` calls Alembic's `command.upgrade(config, "head")` in code (like `dotnet ef database update`). Startup and the test fixture both use it.
- Rules: a merged revision file is never edited; fixes are new revisions. `downgrade()` is kept as generated but is not run or tested.

**Rationale**: Alembic is to SQLAlchemy what EF Migrations is to EF Core: generated from the models, versioned, reviewed as code. It removes the home-made runner. The simple sync `env.py` keeps the moving parts to one short file.

**Alternatives considered**:
- Numbered SQL files and a ~40-line runner (the first plan, like DbUp): no autogenerate and code we would maintain ourselves.
- Alembic's async `env.py` template: longer, and nothing is gained because migrations run before the server starts.
- `Base.metadata.create_all()`: no versioning, no repeatable upgrades (fails NFR-REL-002).

## R4. Configuration and startup

**Decision**: One `Settings` class in `core/config.py` using pydantic-settings, read from environment variables (names are case-insensitive). `load_settings()` builds it; on a validation error it prints one plain-text message to stderr listing each bad key and the rule broken, built from the error's field name and message only (pydantic's raw error text includes the input value, so it is never printed), then exits with code 1. Empty strings count as missing for required keys. A model validator rejects `LOG_LEVEL=DEBUG` with `APP_ENV=production`. Secrets are typed `SecretStr` (prints as `**********`). `Settings` also builds the two database URLs (async for the app, sync for migrations and tests) so no other code assembles connection strings. `APP_VERSION` is a constant in `config.py`.

Startup order in `app/__main__.py`: load settings → set up logging → DEBUG warning if on → `wait_for_database()` (retry every second until `DB_STARTUP_WAIT_SECONDS`, then exit with "database unreachable at host:port", no password) → `run_migrations()` (Alembic upgrade to head; exit on failure) → `uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, log_config=None, access_log=False)`. The FastAPI lifespan in `create_app` calls `init_engine()` on start and `dispose_engine()` on stop.

**Rationale**: pydantic-settings is the standard typed-config library for FastAPI and maps closely to `IOptions<T>` with validation. Reading top to bottom like `Program.cs`, the entry point makes the startup order obvious. Migrating before Uvicorn starts guarantees nothing is served on a half-migrated database. `create_app(settings)` takes settings as a parameter, so tests build the app with test settings and no environment tricks. Uvicorn's own access log is off because our middleware logs requests (avoids duplicate, unmasked lines); `log_config=None` makes Uvicorn use our JSON handler.

**Alternatives considered**:
- `os.environ` reads with hand-written checks: no types, and every rule must be coded by hand.
- Migrations inside the FastAPI `lifespan`: a failure surfaces as Uvicorn's generic "Application startup failed", and tests would migrate the development database by accident unless guarded.
- A `DATABASE_URL` key: one more place to repeat the user and password that the postgres container already reads from `POSTGRES_*`.

## R5. Structured logging, request IDs and masking

**Decision**:
- Built-in `logging`, one `StreamHandler` to stdout, plus a `RotatingFileHandler` (`logs/backend.log`, 10 MB per file, 5 files in total: 4 backups) when `APP_ENV=development`. At startup, rotated files older than `LOG_RETENTION_DAYS` are deleted.
- One `JsonFormatter` writes the fields in [contracts/log-format.md](contracts/log-format.md). Extra fields are passed as `extra={"data": {...}}` and merged into the line.
- `request_id_var: ContextVar[str | None]` (Python's `AsyncLocal<T>`), set by the middleware and read by the formatter, so every line written during a request carries the ID without passing it around.
- Masking in `core/masking.py`, called by the formatter on every record at every level:
  1. `mask_data()` walks dicts and lists and replaces the value of any key whose name contains `password`, `passwd`, `secret`, `token`, `api_key`, `apikey`, `authorization`, `cookie`, `session`, `invite` or `credential` (case-insensitive) with `***`. Two narrow exceptions stay readable because later features must log them: numeric values under keys ending in `tokens` (token counts) and `session_id`/`sessionId` (the browser tab ID), as listed in [contracts/log-format.md](contracts/log-format.md). Query strings are parsed into pairs and masked the same way.
  2. `scrub_text()` runs on the final message, data and exception text: `Bearer <value>`, `key=value` pairs with the sensitive names above, `user:password@` in URLs, and the literal values of all configured `SecretStr` settings (at least 4 characters long) are replaced with `***`.
- `logging.getLogger("security")` is the dedicated security logger (FR-018). Nothing writes to it yet; a test checks its lines carry `"logger": "security"`.
- Level from `LOG_LEVEL` on the root logger. At `DEBUG` a startup warning says content logging is on and is for development only.
- The `sqlalchemy` logger is pinned to `WARNING` at every `LOG_LEVEL`. Without this it inherits the root level, and SQLAlchemy writes every SQL statement and its parameters at INFO.

**Rationale**: The built-in module is what every Python library already logs through, so Uvicorn, SQLAlchemy and Alembic lines become JSON and get masked too. SQLAlchemy's SQL echo is off (`echo=False`) and its statement log is never enabled, at any level including DEBUG, because statements can carry parameter values. Masking in the formatter, not at call sites, means no line can forget it (SC-004). Two layers cover both structured data (key names) and free text such as exception messages and connection strings. Masking known secret values is the last safety net.

**Alternatives considered**:
- structlog: excellent, but a second logging model to learn on top of `logging`.
- python-json-logger: saves about 20 lines but does not solve masking or request IDs.
- Passing the request ID explicitly to every function: noisy, and library log lines would miss it.

## R6. Request pipeline: request ID, request log, security headers, errors

**Decision**: One pure ASGI middleware, `RequestContextMiddleware` in `core/middleware.py`, outermost in the stack. For each HTTP request it:
1. Takes `X-Request-ID` if it matches `^[A-Za-z0-9._-]{1,128}$`, otherwise generates `uuid4().hex`; sets `request_id_var`.
2. Wraps `send` to add `X-Request-ID` and the security headers to the response start, and to count response bytes. It wraps `receive` to count request bytes. Bodies pass through unbuffered; at DEBUG, up to 64 KB of each body is also kept for the detail line.
3. Calls the app. If an exception escapes and the response has not started, it logs at ERROR with the stack trace and sends a 500 with the generic error body (FR-017). It does not re-raise, so Starlette's fallback handler never prints an unmasked trace.
4. Logs one INFO line `request` with method, route, status, duration and byte counts (FR-013). At DEBUG it logs one more line `request detail` with masked headers, query and bodies (FR-014).
5. Resets the context variable.

Inside it, Starlette's `CORSMiddleware` with `allow_origins=[APP_ORIGIN]`, `allow_credentials=True`, methods `GET, POST, PATCH, DELETE`, headers `Content-Type, X-Request-ID`, exposing `X-Request-ID` (FR-007).

Exception handlers in `core/errors.py` convert `HTTPException` (404, 405 and others) and `RequestValidationError` (422) to the error shape (R7).

The `route` field uses the matched route template when the router provides one, otherwise the path without its query string. Whether FastAPI exposes the template in the ASGI scope (`scope["route"]`) for the pinned version is checked during implementation; the path fallback keeps the field useful either way.

**Rationale**: One middleware means one place to read for "what happens to every request", and ordering problems disappear: preflight responses, 404s and crashes all get the ID and headers. A pure ASGI middleware is used instead of FastAPI's `@app.middleware("http")` because it passes streamed bodies through untouched, which BE-05 needs, and because it can count and sample bodies without consuming them. It is the same shape as ASP.NET Core middleware: receive the context, call `next`, act on the way back.

**Alternatives considered**:
- `@app.middleware("http")` (BaseHTTPMiddleware): shorter, but reading the body inside it is awkward and it has known limits with streaming responses.
- Separate middlewares for ID, headers and logging: three classes whose order matters, for no benefit.
- `app.exception_handler(Exception)`: Starlette runs it outside all middleware, so the response would miss our headers.

**Security headers** (FR-006): `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`. Strict because the backend serves only JSON now; X-01 relaxes CSP for the Angular files.

## R7. Response shapes

**Decision**: See [contracts/http-api.md](contracts/http-api.md).
- `/healthz`: 200 `{"status": "ok"}`.
- `/readyz`: 200 `{"status": "ready", "checks": {"database": "ok"}}`, or 503 `{"status": "not_ready", "checks": {"database": "unreachable"}, "request_id": "..."}`.
- Every error: `{"error": {"code": "<snake_case>", "message": "<user-safe text>", "request_id": "<id>"}}`; 422 adds `"fields": [{"field": "body.x", "issue": "..."}]` without input values.

**Rationale**: Small, flat and the same for every error, so the frontend (FE-06) shows `message` and `request_id` from one place. `code` gives later features a stable value to branch on, matching the "category" in the stream `error` event (architecture.md section 4). Validation details omit the submitted values so a password typed into a bad request is never echoed back.

**Alternatives considered**:
- RFC 9457 Problem Details (ASP.NET Core's `ProblemDetails`): familiar, but `type` URIs and `title` have no consumer here; the shape can be adopted later by adding fields.
- FastAPI's default `{"detail": ...}`: inconsistent between error kinds and echoes input values on 422.

## R8. Test setup

**Decision**:
- `pytest` with plain synchronous tests. FastAPI's `TestClient` (needs `httpx`) runs the async app, including its lifespan, so no async test plugin is needed in this feature.
- `tests/unit/`: config validation, masking, JSON format, request ID rules, layer rules (imports in `api/` and `services/`), and the readiness response with an unreachable database (`POSTGRES_HOST=127.0.0.1`, port 1). No database needed; runs anywhere.
- `tests/integration/`: a session fixture connects to the server's `postgres` maintenance database, runs `DROP DATABASE IF EXISTS <POSTGRES_DB>_test WITH (FORCE)` and `CREATE DATABASE`, calls `run_migrations()` against it (so every run tests the real Alembic path), and yields test settings pointing at it. It refuses to run if the test name equals the development name. After each test, `messages` and `threads` are emptied and users other than the development user are deleted.
- Schema-rule tests (cascade, uniqueness, foreign keys, checks) use a synchronous SQLAlchemy `Session` on the same models with the sync psycopg URL. The async engine belongs to the app's event loop inside `TestClient`; using it from a second loop in tests is a known source of errors, and the sync session avoids that.
- From BE-06, async query functions are tested with the anyio pytest plugin that FastAPI already installs (`@pytest.mark.anyio`), each test creating its own engine with `NullPool`. Nothing to add now.
- Log assertions use a fixture that attaches our `JsonFormatter` to an in-memory handler and parses each line as JSON.
- Command: `docker compose run --rm app pytest` (Compose starts `db` first). `pytest tests/unit` also runs on the host with no Docker.

**Rationale**: Meets FR-027 (separate database, never touches development data) and NFR-TST-001 (offline, free). A fresh database per run is simpler and more predictable than rolling back transactions, and it exercises the real migration path every time.

**Alternatives considered**:
- Testcontainers (a throwaway container per run): needs Docker access from inside the test container.
- Transaction rollback per test on the development database: rejected in clarification Q1.
- pytest-asyncio: not needed now; the anyio plugin covers BE-06 without a new dependency.

## R9. Docker Compose and image

**Decision**:
- Root `Dockerfile`: `python:3.12-slim`, install `backend/requirements-dev.txt`, copy `backend/`, create and switch to a non-root `app` user, `WORKDIR /app`, `CMD ["python", "-m", "app"]`. `.dockerignore` excludes `.env*` (except `.env.example`), `.git`, `frontend/`, `logs/`, caches.
- `docker-compose.yml`:
  - `db`: `postgres:16-alpine`, `env_file: .env`, volume `pgdata:/var/lib/postgresql/data`, health check `pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"` every 5 s, no `ports`.
  - `app`: `build: .`, `env_file: .env`, `ports: ["${WEB_PORT:-8090}:8000"]`, `depends_on: db: condition: service_healthy`, health check running a one-line Python `urllib` call to `http://localhost:8000/readyz` every 10 s (the slim image has no curl), volume `./logs:/app/logs` so the development log file is visible on the host.
  - Both: `logging: driver json-file, max-size 10m, max-file 5`.
- The `./logs` bind mount works as-is on Docker Desktop for Windows. On a Linux host the folder must be writable by the container's non-root user; the quickstart notes this if it ever matters.
- New Alembic revisions are generated inside the container with the source mounted, so the file lands in the repository: `docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id 0002 -m "..."` (quickstart).
- Running as non-root and container log rotation belong to X-01 (NFR-DEP-009, NFR-DEP-012), but each is two or three lines, so they are included now rather than rewritten later.

**Rationale**: Exactly the two-container shape in architecture.md section 9. The health-check chain gives start order (FR-020). One image with dev tools keeps `docker compose run --rm app pytest` working with no extra build target.

**Alternatives considered**:
- `backend/Dockerfile` now, moved to the root in X-01: extra churn.
- Installing curl for the health check: extra package just for a check that Python already does.
- Publishing the database port for local tools: allowed on loopback only (`127.0.0.1:5434`, FR-021), so pgAdmin works; never on `0.0.0.0`.
