---

description: "Task list for 001-backend-base"
---

# Tasks: Backend Base

**Input**: Design documents from `specs/001-backend-base/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. The spec asks for an automated test or documented manual check for every FR (FR-027, FR-028, User Story 5), and the constitution says each change ships with its tests. Within each story, write the tests first and see them fail.

**Organization**: Tasks are grouped by user story so each story can be built and checked on its own.

## User Stories and Roadmap Milestones

| User story | Roadmap milestone ([roadmap](../../docs/roadmap.md)) |
|------------|------------------------------------------------------|
| US1 Start the stack and see it is healthy | BE-01 |
| US2 Configure through environment variables | BE-01 |
| US3 Trace a request through structured logs | BE-02 |
| US4 Database tables created by a repeatable migration | BE-03 |
| US5 Run the test suite with one command, offline and free | Proof across BE-01, BE-02 and BE-03 |

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: Which user story this task belongs to (US1 to US5 from spec.md)
- **(Req: ...)** at the end of each task: the requirement IDs it delivers (constitution Principle I). Spec FR IDs trace to SRS IDs in [spec.md](spec.md)
- Paths are relative to the repository root. Backend code is under `backend/`.

## Rules for Every Task

- Follow the Layer Rules in [plan.md](plan.md): `api/` never imports `sqlalchemy` or opens a session; only `db/` builds queries; the one allowed exception is `api/health.py` calling `app.db.session.ping_database`.
- Full type hints; `mypy --strict` must pass. Add a one-line comment on first use of any construct in the plan's "Python Constructs a C# Developer Will Meet" table.
- No message text, bodies or secrets in logs at INFO and above (Principle III).
- Run tests with `docker compose run --rm app pytest` (rebuild with `docker compose build app` after changing dependencies or the Dockerfile).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, dependencies, tool settings, image.

- [X] T001 Create the backend skeleton with empty package files: `backend/app/__init__.py`, `backend/app/api/__init__.py`, `backend/app/core/__init__.py`, `backend/app/db/__init__.py`, and empty folders `backend/tests/unit/` and `backend/tests/integration/` (no `__init__.py` in test folders; test file names must be unique across both) (Req: FR-008)
- [X] T002 Create `backend/requirements.txt` with exact pins (latest stable at implementation time) for: `fastapi`, `uvicorn`, `pydantic-settings`, `sqlalchemy[asyncio]` (2.0.x), `alembic`, `psycopg[binary]` (3.x). No other runtime packages (Req: FR-019, FR-023)
- [X] T003 [P] Create `backend/requirements-dev.txt` containing `-r requirements.txt` plus exact pins for `pytest`, `httpx`, `ruff`, `mypy` (Req: FR-027)
- [X] T004 [P] Create `backend/pyproject.toml` with tool settings only (no `[project]` table): `[tool.pytest.ini_options]` with `testpaths = ["tests"]`, `pythonpath = ["."]`, `addopts = "-ra --strict-markers"`; `[tool.ruff]` with `target-version = "py312"`, `line-length = 120`, lint rules `E, F, I, UP, B, SIM`; `[tool.mypy]` with `python_version = "3.12"`, `strict = true`, `files = ["app"]` (Req: FR-027, NFR-MNT-004)
- [X] T005 [P] Create `.dockerignore` at the repository root excluding `.env`, `.env.*` (but keeping `!.env.example`), `.git`, `frontend/`, `logs/`, `**/__pycache__`, `**/.pytest_cache`, `**/.ruff_cache`, `**/.mypy_cache`, `.venv`, `specs/`, `docs/` (Req: FR-002, NFR-DEP-009)
- [X] T006 Create `Dockerfile` at the repository root (research.md R9): `FROM python:3.12-slim`; `ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1`; `WORKDIR /app`; copy `backend/requirements.txt` and `backend/requirements-dev.txt` and `pip install --no-cache-dir -r requirements-dev.txt`; copy `backend/` to `/app`; create a non-root user `app`, create `/app/logs` owned by it, `USER app`; `EXPOSE 8000`; `CMD ["python", "-m", "app"]` (Req: FR-019, NFR-DEP-009)

**Checkpoint**: `docker build .` succeeds.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Settings, basic JSON logging, database session code, Alembic wiring, app factory, entry point, Compose and the test fixtures. Every story depends on these.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T007 Create `backend/app/core/config.py`: `APP_VERSION = "0.1.0"`; `class Settings(BaseSettings)` (comment: like `IOptions<T>` bound from configuration) with one field per key in [contracts/configuration.md](contracts/configuration.md), named as the key in lower case, with the contract's required flag, range and default (the contract is the only place these values are written); `postgres_password` is a `SecretStr`, `app_env` and `log_level` are `Literal[...]` of the allowed values; `model_config` reads environment variables case-insensitively and ignores unknown keys; properties `async_database_url` (`postgresql+psycopg://...`) and `sync_database_url` (same driver, used by Alembic and tests) built with `sqlalchemy.URL.create` so special characters in the password are safe; method `secret_values() -> list[str]` returning the plain values of all `SecretStr` fields; a plain `load_settings() -> Settings` (US2 adds the friendly error message) (Req: FR-001, FR-011)
- [X] T008 [P] Create `backend/app/core/logging.py`: `request_id_var: ContextVar[str | None]` (comment: like `AsyncLocal<T>`); `class JsonFormatter(logging.Formatter)` constructed as `JsonFormatter(env: str)` (the version comes from `APP_VERSION`), writing one JSON object per line with `ts` (UTC ISO 8601 with milliseconds and `Z`), `level`, `logger`, `message`, `env`, `version`, `request_id` (from `request_id_var`, `null` outside a request), the keys of `record.data` when `extra={"data": {...}}` is passed, and `exception` (formatted traceback) when present; `setup_logging(settings: Settings) -> None` that clears root handlers, adds one stdout `StreamHandler` with `JsonFormatter`, sets the root level from `settings.log_level`, pins `logging.getLogger("sqlalchemy")` to `WARNING`, and makes `uvicorn`, `uvicorn.error` and `alembic` loggers propagate to root with no own handlers (Req: FR-009, FR-011)
- [X] T009 [P] Create `backend/app/db/models.py` with only `class Base(DeclarativeBase): pass` (comment: the model part of a `DbContext`; entity classes register on it). Models come in US4 (Req: FR-024)
- [X] T010 Create `backend/app/db/session.py` (depends on T007): module-level engine and session factory set by `init_engine(settings)` (`create_async_engine(settings.async_database_url, pool_pre_ping=True, connect_args={"connect_timeout": 2})` and `async_sessionmaker(engine, expire_on_commit=False)`; comment: like registering a `DbContext` factory once); `async dispose_engine()`; `new_session() -> AsyncSession` for `async with new_session() as session:` (raises a clear `RuntimeError` if `init_engine` was not called); `async ping_database() -> bool` running `SELECT 1` inside `asyncio.wait_for(..., timeout=2)` and returning `False` on any error; synchronous `wait_for_database(settings) -> bool` that retries a plain `psycopg.connect(..., connect_timeout=2)` every second, logs INFO `waiting for database` on each failed try (logger `app.startup`), and returns `False` after `db_startup_wait_seconds` (Req: FR-004, FR-023)
- [X] T011 [P] Create Alembic files (research.md R3): `backend/alembic.ini` containing only `[alembic]` with `script_location = migrations` and `file_template = %%(rev)s_%%(slug)s` (no `sqlalchemy.url`, no logging sections); `backend/migrations/script.py.mako` (standard Alembic template); `backend/migrations/versions/.gitkeep`; `backend/migrations/env.py`, the short synchronous version: take the URL from `config.attributes["database_url"]` if set, otherwise from `load_settings().sync_database_url`; `target_metadata = Base.metadata` (import `app.db.models`); never call `logging.config.fileConfig`; run online migrations with `create_engine(url, poolclass=NullPool)` inside `context.begin_transaction()`; offline mode raises `NotImplementedError` (Req: FR-023)
- [X] T012 Create `backend/app/db/migrate.py` (depends on T011): `run_migrations(settings: Settings) -> None` builds `alembic.config.Config` from the absolute path of `backend/alembic.ini`, sets `config.attributes["database_url"] = settings.sync_database_url` (not `set_main_option`, which breaks on `%` in passwords), calls `command.upgrade(config, "head")` (comment: like `dotnet ef database update`), then logs INFO `migrations complete` with `revision` (current head) on logger `app.db.migrate`; on any exception logs ERROR `migration failed` with the exception and re-raises (Req: FR-023)
- [X] T013 Create `backend/app/main.py` (depends on T008, T010): `create_app(settings: Settings) -> FastAPI` with a `lifespan` (comment: like `IHostedService.StartAsync`/`StopAsync`) that calls `init_engine(settings)` on start and `await dispose_engine()` on stop; `docs_url=None`, `redoc_url=None`, `openapi_url="/openapi.json"` only when `settings.app_env == "development"`, otherwise `None`; store `settings` on `app.state.settings`. No routes yet (Req: FR-003, FR-008)
- [X] T014 Create `backend/app/__main__.py` (depends on T012, T013), reading top to bottom like `Program.cs`, split so the exit paths can be tested: `run(settings: Settings) -> int` does `setup_logging(settings)` → if not `wait_for_database(settings)`: log ERROR `database unreachable` with `host`, `port`, `waited_seconds` (never the password) on logger `app.startup` and `return 1` → `run_migrations(settings)`, on any exception `return 1` (`run_migrations` has already logged ERROR `migration failed`) → `uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, log_config=None, access_log=False)` → `return 0`; `main() -> None` is only `sys.exit(run(load_settings()))`; plus `if __name__ == "__main__": main()` (Req: FR-001, FR-023)
- [X] T015 Create `docker-compose.yml` at the repository root (research.md R9): service `db` with `image: postgres:16-alpine`, `env_file: .env`, volume `pgdata:/var/lib/postgresql/data`, healthcheck `["CMD-SHELL", "pg_isready -U \"$$POSTGRES_USER\" -d \"$$POSTGRES_DB\""]` interval 5s timeout 3s retries 10, no `ports`; service `app` with `build: .`, `env_file: .env`, `ports: ["${WEB_PORT:-8090}:8000"]`, `depends_on: db: condition: service_healthy`, volume `./logs:/app/logs`; both services with `logging: driver: json-file, options: max-size: "10m", max-file: "5"`; top-level `volumes: pgdata: {}` (Req: FR-019, FR-020, FR-021, FR-022, NFR-DEP-012)
- [X] T016 [P] Create `backend/tests/conftest.py` (unit-safe, no database): a `make_settings(**overrides) -> Settings` helper that passes **every** `Settings` field explicitly (`postgres_db="chatapp"`, `postgres_user="chatapp"`, `postgres_password="test-password-123"`, every other field at its contract default, then the overrides), so environment variables set by the container's `.env` can never leak into a unit test; and a `log_lines` fixture that attaches `JsonFormatter(env="test")` to an in-memory handler on the root logger, sets the root level to `INFO` (a test that needs DEBUG calls `logging.getLogger().setLevel(logging.DEBUG)`), restores the previous level and handlers at teardown, and returns a function giving the captured lines parsed as `list[dict]` (Req: FR-027)
- [X] T017 Create `backend/tests/integration/conftest.py` (depends on T012, T013, T016): session fixture `test_settings` = `load_settings()` with `postgres_db` replaced by `f"{postgres_db}_test"`, failing with a clear message if the two names are equal; helpers `recreate_database(settings, name) -> Settings`, which connects with psycopg (autocommit) to the `postgres` maintenance database, runs `DROP DATABASE IF EXISTS <name> WITH (FORCE)` and `CREATE DATABASE <name>` (name quoted with `psycopg.sql.Identifier`), runs `run_migrations` on it and returns settings pointing at it, and `drop_database(settings, name)`; session fixture `test_database` = `recreate_database(test_settings, test_settings.postgres_db)`; fixture `client` yielding `TestClient(create_app(test_settings))` used as a context manager (so the lifespan runs) and depending on `test_database` (Req: FR-027)

**Checkpoint**: `cp .env.example .env` then `docker compose up --build` starts `db`, then `app`, which logs `migrations complete` and serves (404 on every path for now). `docker compose run --rm app pytest` runs (no tests yet).

---

## Phase 3: User Story 1 - Start the stack and see it is healthy (Priority: P1) 🎯 MVP

**Goal**: `/healthz` and `/readyz` (also under `/api/v1`) with the bodies in [contracts/http-api.md](contracts/http-api.md); readiness follows the database; Compose reports the app healthy. Covers FR-003 to FR-005, FR-008, FR-019 to FR-022.

**Independent Test**: quickstart.md sections 1 and 2.

### Tests for User Story 1 ⚠️ write first, see them fail

- [X] T018 [P] [US1] Write `backend/tests/unit/test_health_without_database.py`: build `create_app(make_settings(postgres_host="127.0.0.1", postgres_port=1))` in a `TestClient`; `GET /healthz` and `GET /api/v1/healthz` return 200 `{"status": "ok"}`; `GET /readyz` and `GET /api/v1/readyz` return 503 with `status == "not_ready"` and `checks == {"database": "unreachable"}`, each answered in under 3 seconds (the target is 2 seconds, from the 2-second database timeout; the extra second is slack for slow test machines) (Req: FR-003, FR-004, FR-005)
- [X] T019 [P] [US1] Write `backend/tests/integration/test_health.py` (uses `client`): `GET /healthz`, `/readyz`, `/api/v1/healthz`, `/api/v1/readyz` all return 200 with exactly the contract bodies (`{"status": "ok"}` and `{"status": "ready", "checks": {"database": "ok"}}`) (Req: FR-003, FR-004, FR-005)
- [X] T020 [P] [US1] Write `backend/tests/unit/test_startup.py` (uses `log_lines` and `monkeypatch`; no database; replaces `uvicorn.run` in `app.__main__` with a function that fails the test if called, and replaces `setup_logging` in `app.__main__` with a no-op so the `log_lines` handler is not removed): (a) `wait_for_database(make_settings(postgres_host="127.0.0.1", postgres_port=1, db_startup_wait_seconds=1))` returns `False` within 5 seconds; (b) unreachable database: `run(...)` with the same settings returns `1`, and the captured lines include an ERROR `database unreachable` on `app.startup` with `host` and `port`; (c) failing migration (FR-023): with `wait_for_database` patched to return `True` and `alembic.command.upgrade` patched to raise `RuntimeError`, `run(make_settings())` returns `1` and the captured lines include an ERROR `migration failed` on `app.db.migrate` with an `exception` field; in all cases no captured line contains `test-password-123` (Req: FR-001, FR-023)
- [X] T021 [P] [US1] Write `backend/tests/unit/test_layers.py` (FR-008): parse every `.py` file under `backend/app/api/` and, if it exists, `backend/app/services/` with `ast`; fail if any imports `sqlalchemy`; fail if any file in `app/api/` imports from `app.db` except `app/api/health.py` importing `ping_database` from `app.db.session` (Req: FR-008)

### Implementation for User Story 1

- [X] T022 [US1] Create `backend/app/api/health.py`: `router = APIRouter()`; `GET /healthz` returns `{"status": "ok"}` without touching the database; `GET /readyz` awaits `ping_database()` and returns 200 `{"status": "ready", "checks": {"database": "ok"}}` or a 503 `JSONResponse` `{"status": "not_ready", "checks": {"database": "unreachable"}, "request_id": request_id_var.get()}`; a short comment that this is the one allowed `api → db` call (plan, Layer Rules) (Req: FR-003, FR-004)
- [X] T023 [US1] Register the health router twice in `backend/app/main.py`: `app.include_router(health.router)` and `app.include_router(health.router, prefix="/api/v1")` (Req: FR-005)
- [X] T024 [US1] Add the `app` health check to `docker-compose.yml`: `["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/readyz', timeout=2)"]`, interval 10s, timeout 3s, retries 3, start_period 20s (Req: FR-020)
- [X] T025 [US1] Run quickstart.md sections 1 and 2 by hand (start, three `curl.exe` calls, stop and start `db`) and confirm SC-001 and SC-002; also run `docker compose port db 5432` and confirm it prints nothing (FR-021: the database port is not published) (Req: FR-019, FR-020, FR-021, FR-022)

**Checkpoint**: the stack starts with one command, both checks answer, readiness follows the database.

---

## Phase 4: User Story 2 - Configure through environment variables (Priority: P1)

**Goal**: a missing or invalid key stops startup with a message naming it, never the value; `.env.example` lists every key. Covers FR-001, FR-002, the production half of FR-015.

**Independent Test**: quickstart.md section 3.

### Tests for User Story 2 ⚠️ write first, see them fail

- [X] T026 [P] [US2] Write `backend/tests/unit/test_config.py` using `monkeypatch` to set and delete environment variables and calling `load_settings()` inside `pytest.raises(SystemExit)` with `capsys`; an autouse fixture in the file first deletes every key from [contracts/configuration.md](contracts/configuration.md) with `monkeypatch.delenv(..., raising=False)`, so the container's `.env` values never leak in; for each of `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, both missing and set to `""` → exit code 1 and stderr contains `<KEY>: missing`; `LOG_LEVEL=LOUD` → stderr contains `LOG_LEVEL: must be one of DEBUG, INFO, WARNING, ERROR`; `LOG_LEVEL=DEBUG` with `APP_ENV=production` → `LOG_LEVEL: DEBUG is not allowed when APP_ENV is production`; `POSTGRES_PORT=0` → names `POSTGRES_PORT`; `APP_ORIGIN=http://localhost:8090/app` and `APP_ORIGIN=ftp://localhost` → `APP_ORIGIN: must be an http or https origin with no path`; no stderr output ever contains the password value or the invalid input; `LOG_LEVEL=debug` with `APP_ENV=development` is accepted as `DEBUG`; with `APP_ENV` unset the value is `production`; every default matches [contracts/configuration.md](contracts/configuration.md) (Req: FR-001, FR-007, FR-011, FR-015)
- [X] T027 [P] [US2] Write `backend/tests/unit/test_env_example.py`: find `.env.example` in the first of `Path(__file__).parents[2]` (inside the container: `/app`) or `parents[3]` (on the host: the repository root) that has it; parse its `KEY=value` lines; assert every `Settings` field name in upper case is present, and that the line directly above each of those keys is a `#` comment (FR-002: each key has a one-line comment) (Req: FR-002)

### Implementation for User Story 2

- [X] T028 [US2] Extend `backend/app/core/config.py`: a `field_validator` turning `""` into missing for `postgres_db`, `postgres_user`, `postgres_password`; a `field_validator(mode="before")` upper-casing `log_level`; a `field_validator` on `app_origin` accepting only an `http` or `https` URL with a host and no path (other than empty), query or fragment; a `model_validator(mode="after")` rejecting `DEBUG` with `production`; make `load_settings()` catch `ValidationError` and print to stderr `Configuration error. Fix these environment variables (see .env.example):` followed by one line per error `  <FIELD IN UPPER CASE>: <rule>` built only from the error's location and a fixed rule text (`missing`, `must be one of ...`, `must be between X and Y`, `must be an http or https origin with no path`, `DEBUG is not allowed when APP_ENV is production`), never from the error's `input`, then `raise SystemExit(1)` (Req: FR-001, FR-007, FR-011, FR-015)
- [X] T029 [US2] Update `.env.example`: add `POSTGRES_HOST=db` (database host, the Compose service name), `POSTGRES_PORT=5432`, `DB_STARTUP_WAIT_SECONDS=30` (how long startup waits for the database), each with a one-line comment; keep the values `APP_ENV=development`, `APP_ORIGIN=http://localhost:8090`, `WEB_PORT=8090`, `LOG_LEVEL=INFO`, `LOG_RETENTION_DAYS=14`; and add a one-line comment directly above each existing key that lacks one: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `APP_ORIGIN` (the only allowed CORS origin) and `LOG_RETENTION_DAYS` (days to keep development log files), so every key the backend reads passes T027 (Req: FR-002)
- [X] T030 [US2] Add `COPY .env.example /app/.env.example` to `Dockerfile` so `test_env_example.py` can read it inside the container (the file holds no secrets) (Req: FR-002)
- [X] T031 [US2] Run quickstart.md section 3 by hand and confirm SC-006; confirm `git check-ignore .env` prints `.env` (Req: FR-001, FR-002)

**Checkpoint**: bad configuration never starts the backend and never prints a secret.

---

## Phase 5: User Story 3 - Trace a request through structured logs (Priority: P2)

**Goal**: request IDs in and out, the request log line, DEBUG detail, masking at every level, security headers, CORS, the error shape and the logged 500. Covers FR-006, FR-007, FR-009 to FR-018 and the development half of FR-015.

**Independent Test**: quickstart.md section 4.

### Tests for User Story 3 ⚠️ write first, see them fail

- [X] T032 [P] [US3] Write `backend/tests/unit/test_masking.py` for `mask_data` and `scrub_text` ([contracts/log-format.md](contracts/log-format.md), Masking): values of keys containing `password`, `passwd`, `secret`, `token`, `api_key`, `apikey`, `authorization`, `cookie`, `session`, `invite`, `credential` (any letter case, nested in dicts and lists) become `***`; `Authorization`, `Cookie`, `Set-Cookie` headers become `***`; query string `?token=abc&page=2` keeps `page=2` and masks `token`; free text `Bearer abc.def`, `password=hunter2`, `postgresql://u:pw@host/db` and a registered secret value are masked; a registered secret shorter than 4 characters is not replaced; non-sensitive values are unchanged; the two exceptions in the contract stay readable: `{"input_tokens": 120, "output_tokens": 45}` and `{"session_id": "tab-1"}` are unchanged, while `{"refresh_token": "abc"}`, `{"tokens": "abc"}` (not a number) and `{"session": "abc"}` are masked (Req: FR-016)
- [X] T033 [P] [US3] Write `backend/tests/unit/test_log_format.py` (uses `log_lines`): each line is valid JSON with `ts`, `level`, `logger`, `message`, `env`, `version`, `request_id` (`null` outside a request); `extra={"data": {...}}` keys appear at top level and are masked; an exception line has `exception` with the traceback and a secret in its message is masked; `logging.getLogger("security")` lines carry `"logger": "security"`; at `LOG_LEVEL=DEBUG`, `logging.getLogger("sqlalchemy.engine").isEnabledFor(logging.INFO)` is `False` (Req: FR-009, FR-016, FR-018)
- [X] T034 [P] [US3] Write `backend/tests/unit/test_log_files.py` using `tmp_path` as the log folder: with `app_env="development"` a `RotatingFileHandler` writes `backend.log` with `maxBytes == 10 * 1024 * 1024` and `backupCount == 5`; files in the folder older than `log_retention_days` are deleted at setup and newer ones kept; with `app_env="production"` no file handler is added; `log_startup_warnings(make_settings(app_env="development", log_level="DEBUG"))` logs one WARNING on logger `app.startup` with the message from the contract (Req: FR-010, FR-015)
- [X] T035 [P] [US3] Write `backend/tests/unit/test_request_context.py` using `create_app(make_settings(postgres_host="127.0.0.1", postgres_port=1, ...))` in a `TestClient` (no database needed), plus two test-only routes added with `app.add_api_route`: `POST /test-echo`, which reads the request body and returns 204, and one that raises `RuntimeError("boom password=hunter2")`: a valid `X-Request-ID: manual-check-1` is echoed; an empty, a 129-character and a `bad id!` value are each replaced by a 32-character hex ID; every response (200, 404, 405, 500, 503 and a CORS preflight) has `X-Request-ID`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`; a preflight from `http://localhost:8090` gets `Access-Control-Allow-Origin` and `Access-Control-Allow-Credentials: true`, one from `http://evil.example` gets `400` and no `Access-Control-Allow-Origin` (contract, CORS); at INFO, a `POST /test-echo` with a JSON body gives one `request` line with `method`, `route`, `status`, `duration_ms`, `request_bytes` (equal to the body length), `response_bytes` and no body text anywhere in the captured lines; a `GET /healthz` also gives an INFO `request` line (FR-013); at DEBUG an extra `request detail` line has masked `Authorization` and `Cookie` values, and a 70 KB body sent to `POST /test-echo` appears cut to 64 KB with `"truncated": true`; 404 and 405 bodies match the error shape with `code` `not_found` and `method_not_allowed` and `error.request_id` equal to the response header; the 503 readiness body has `request_id`; the raising route returns 500 `{"error": {"code": "internal_error", "message": "Something went wrong. Please quote the reference if you report it.", "request_id": ...}}`, and one ERROR line `unhandled error` has the same `request_id`, a stack trace, and `***` instead of `hunter2` (Req: FR-006, FR-007, FR-012, FR-013, FR-014, FR-016, FR-017)
- [X] T036 [P] [US3] Write `backend/tests/unit/test_errors.py`: a test-only route with a required body field returns 422 with `error.code == "validation_error"`, `error.fields == [{"field": "body.<name>", "issue": ...}]`, and the submitted values (including a `password` field) never appear in the response body; an `HTTPException(400, "Bad thing")` returns `code` `http_400` and message `Bad thing` (Req: FR-012)

### Implementation for User Story 3

- [X] T037 [P] [US3] Create `backend/app/core/masking.py`: `SENSITIVE_KEY` regex for the names in the contract (case-insensitive); `register_secrets(values: list[str]) -> None` storing values of 4 or more characters; `mask_data(value: object) -> object` walking dicts and lists and masking by key name, except the two exemptions in the contract (numeric values under keys ending in `tokens`; `session_id` and `sessionId`); `mask_query(query: str) -> dict[str, str]` parsing and masking query pairs; `scrub_text(text: str) -> str` replacing `Bearer <value>`, `<sensitive-name>=<value>`, the password in `scheme://user:password@host` and registered secret values with `***` (Req: FR-016)
- [X] T038 [US3] Extend `backend/app/core/logging.py` (depends on T037): `JsonFormatter` applies `mask_data` to `data` and `scrub_text` to `message`, string values and `exception` before writing; `setup_logging(settings, log_dir: Path = Path("logs"))` calls `register_secrets(settings.secret_values())`, and when `app_env == "development"` creates `log_dir`, deletes files in it older than `log_retention_days`, and adds a `RotatingFileHandler(log_dir / "backend.log", maxBytes=10 * 1024 * 1024, backupCount=5)` with `JsonFormatter`; add `security_logger = logging.getLogger("security")` (FR-018) and `log_startup_warnings(settings)` logging the DEBUG WARNING from [contracts/log-format.md](contracts/log-format.md) on `app.startup` (Req: FR-009, FR-010, FR-015, FR-016, FR-018)
- [X] T039 [P] [US3] Create `backend/app/core/errors.py` (research.md R7): `error_body(code: str, message: str, fields: list[dict[str, str]] | None = None) -> dict` reading `request_id_var`; `register_error_handlers(app: FastAPI)` with handlers for Starlette's `HTTPException` (404 `not_found` "The requested resource was not found.", 405 `method_not_allowed` "This method is not allowed here.", other status `http_<status>` with the string detail or a generic message) and `RequestValidationError` (422 `validation_error` "The request is invalid." plus `fields` from each error's `loc` joined with `.` and `msg`, never `input`) (Req: FR-012)
- [X] T040 [US3] Create `backend/app/core/middleware.py` (depends on T038, T039; research.md R6): pure ASGI class `RequestContextMiddleware` (comment: like ASP.NET Core middleware calling `next`) that, for `http` scopes only: picks the request ID (`^[A-Za-z0-9._-]{1,128}$` or `uuid4().hex`) and sets `request_id_var`; wraps `send` to add `X-Request-ID` and the three security headers to `http.response.start`, record the status and count response bytes; wraps `receive` to count request bytes; when `logging.getLogger("app.request").isEnabledFor(logging.DEBUG)` (so the level set by `setup_logging`, or by a test, decides) keeps up to 64 KB of each body; on an exception before the response started, logs ERROR `unhandled error` with `exc_info` on logger `app.request` and sends a 500 JSON `error_body("internal_error", ...)` with the headers, without re-raising; then logs INFO `request` with `method`, `route` (`scope["route"].path` if present, else the path), `status`, `duration_ms`, `request_bytes`, `response_bytes`, and at DEBUG a `request detail` line with masked `query`, headers and bodies (JSON-parsed when possible, `truncated: true` past 64 KB); finally resets `request_id_var` (Req: FR-006, FR-012, FR-013, FR-014, FR-016, FR-017)
- [X] T041 [US3] Wire it up in `backend/app/main.py`: `register_error_handlers(app)`; `app.add_middleware(CORSMiddleware, allow_origins=[settings.app_origin], allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-Request-ID"], expose_headers=["X-Request-ID"])`; then `app.add_middleware(RequestContextMiddleware)` last so it is outermost (comment: the last middleware added runs first) (Req: FR-007, FR-012)
- [X] T042 [US3] Call `log_startup_warnings(settings)` inside `run()` in `backend/app/__main__.py`, right after `setup_logging(settings)` (Req: FR-015)
- [X] T043 [US3] Run quickstart.md section 4 by hand (request ID echo, 404 body, INFO without bodies, DEBUG with masked `Authorization` and `Cookie`, `logs/backend.log` on the host) and confirm SC-003 to SC-005 (Req: FR-012, FR-013, FR-014, FR-015, FR-016)

**Checkpoint**: every response carries a request ID that leads to its log lines; secrets never appear in logs.

---

## Phase 6: User Story 4 - Database tables created by a repeatable migration (Priority: P2)

**Goal**: models and the `0001` revision for `users` (with the development user), `threads` and `messages`, enforcing every rule in [data-model.md](data-model.md). Covers FR-023 to FR-026.

**Independent Test**: quickstart.md section 5.

### Tests for User Story 4 ⚠️ write first, see them fail

- [X] T044 [P] [US4] Write `backend/tests/integration/test_migrations.py` (uses `test_database`, `test_settings`): tables `users`, `threads`, `messages`, `alembic_version` exist; `alembic_version.version_num == "0001"`; exactly one user with id `00000000-0000-0000-0000-000000000001`, login `dev`, display name `Development User`; calling `run_migrations(test_settings)` again changes nothing and still one user; `alembic.autogenerate.compare_metadata` between `Base.metadata` and the migrated database returns no differences, run with `compare_server_default=True` and an `include_object` filter that leaves out expression-based indexes (`ux_users_login_identifier_lower`), because Alembic cannot compare those reliably; a comment in the test says so, and the index itself is proven by the `DEV`/`dev` case in T045; a failing revision leaves nothing behind: copy `backend/migrations` to `tmp_path`, add revision `9999` (down_revision `0001`) that creates table `should_not_exist` then runs `SELECT 1/0`, create a scratch database with `recreate_database(test_settings, f"{test_settings.postgres_db}_scratch")` (already migrated to `0001`), run `command.upgrade` with the copied script location against it, assert it raises, `should_not_exist` does not exist and `version_num` is still `0001`, and finally `drop_database(...)` the scratch database (in a `finally` block) (Req: FR-023, FR-024, FR-026)
- [X] T045 [P] [US4] Write `backend/tests/integration/test_schema_rules.py` with a synchronous SQLAlchemy `Session` on `create_engine(test_settings.sync_database_url)` and the ORM models: deleting a thread deletes its messages; a message with an unknown `thread_id` raises `IntegrityError`; the same `client_message_id` twice in one thread raises `IntegrityError`, the same value in two threads is allowed, two assistant messages with `client_message_id=None` in one thread are allowed; a thread with `owner_id=None` or an unknown owner raises `IntegrityError`; inserting user `DEV` when `dev` exists raises `IntegrityError`; `role="system"`, `status="done"` and `title_source="auto"` each raise `IntegrityError`; loading a `Thread` without `selectinload` and touching `thread.messages` raises `sqlalchemy.exc.InvalidRequestError`, and with `selectinload(Thread.messages)` it works (Req: FR-025, FR-026)
- [X] T046 [US4] Add an autouse cleanup fixture to `backend/tests/integration/conftest.py`: after each test that used the database, delete all rows from `messages` and `threads` and every user except `DEV_USER_ID` (sync connection, one transaction) (Req: FR-027)

### Implementation for User Story 4

- [X] T047 [US4] Add `DEV_USER_ID` and the `User`, `Thread` and `Message` models to `backend/app/db/models.py` exactly as [data-model.md](data-model.md) describes them: every column, type, nullability, named constraint, index, foreign key and relationship there (data-model.md is the only place these are written). Two rules for the code: declare every database default on the model with `server_default` (`""`, `"complete"`, `func.now()`), so the model fully describes the table and the T044 comparison checks them; and give every relationship `lazy="raise"`. Comment `Mapped`, `mapped_column`, `relationship(lazy="raise")` per the plan's table (Req: FR-024, FR-025, FR-026)
- [X] T048 [US4] Create `backend/migrations/versions/0001_initial.py`: generate with `docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id 0001 -m "initial"`, then review and fix by hand: the `ux_users_login_identifier_lower` expression index (`sa.text("lower(login_identifier)")`), all three named check constraints, the unique constraint, `ondelete="CASCADE"` on `messages.thread_id`, `server_default` values for `text`, `status` and the timestamps; add `op.bulk_insert` of the development user; `downgrade()` drops the three tables in reverse order (Req: FR-023, FR-024, FR-025, FR-026)
- [X] T049 [US4] Run quickstart.md section 5 by hand (tables, `alembic_version`, one `dev` user, `down` and `up --build` keeps data and logs no `Running upgrade`) and confirm SC-007 (Req: FR-022, FR-023)

**Checkpoint**: the schema exists, is repeatable and enforces every rule.

---

## Phase 7: User Story 5 - Run the test suite with one command, offline and free (Priority: P3)

**Goal**: one command runs everything without internet or keys, and never touches development data. Covers FR-027, FR-028.

**Independent Test**: quickstart.md section 6.

### Tests for User Story 5 ⚠️ write first, see them fail

- [X] T050 [P] [US5] Write `backend/tests/integration/test_test_database.py`: `test_settings.postgres_db` ends with `_test` and differs from `load_settings().postgres_db`; `SELECT current_database()` on a sync connection from `test_settings.sync_database_url` returns the test name (Req: FR-027)
- [X] T051 [P] [US5] Write `backend/tests/unit/test_no_keys_needed.py`: with `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` removed from the environment, `make_settings()` and `create_app(...)` succeed (the base needs no provider key) (Req: FR-027)

### Implementation for User Story 5

- [X] T052 [US5] Create `specs/001-backend-base/test-coverage.md`: a table mapping each FR-001 to FR-028 to the test files and test names that cover it, or to the quickstart section for the manual checks (FR-019 to FR-022 Compose behaviour, FR-002 git ignore); every FR has at least one row (FR-028, NFR-MNT-001) (Req: FR-028)
- [X] T053 [US5] With the development database holding at least one thread row (insert one with `docker compose exec db psql`), disconnect from the internet, run `docker compose run --rm app pytest`, and confirm all tests pass in under 2 minutes and the development row count is unchanged (SC-008, quickstart.md section 6) (Req: FR-027)

**Checkpoint**: every story is covered by tests that run with one command.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: static checks, documents and the final run-through.

- [X] T054 [P] Run `docker compose run --rm app ruff check .`, `ruff format --check .` and `mypy` and fix every finding in `backend/` (Req: NFR-MNT-004)
- [X] T055 [P] Update `docs/architecture.md` (NFR-MNT-005): describe the `api → services → db` layers and their rules, SQLAlchemy 2.0 and Alembic, the error response shape, and change section 10's backend line to `backend/ (app/ api, services, db, core; migrations/; tests/; config/models.yaml)` (Req: NFR-MNT-005)
- [X] T056 [P] Fill the Commands section of `CLAUDE.md` and the run instructions in `README.md`: start (`docker compose up --build`, open `http://localhost:8090`), tests (`docker compose run --rm app pytest`), new migration (`docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id NNNN -m "..."`), lint and types (`docker compose run --rm app ruff check . && mypy`) (Req: FR-019, FR-027)
- [X] T057 Run all of [quickstart.md](quickstart.md) from a clean state (`docker compose down -v`) and fix anything that differs (Req: FR-028)
- [X] T058 Update `docs/status.md` and set BE-01, BE-02 and BE-03 to done in `docs/roadmap.md` (Req: none, workflow task required by constitution Principle VIII)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on Setup. Blocks every story.
- **US1 (Phase 3)** and **US2 (Phase 4)**: depend only on Foundational; independent of each other.
- **US3 (Phase 5)**: depends on Foundational. Independent of US1 and US2, except that T035 also checks the 503 readiness body from US1 (T022). Do US1 first or drop that one assertion until it exists.
- **US4 (Phase 6)**: depends on Foundational only.
- **US5 (Phase 7)**: depends on US4 (T050 and T053 need the schema and the cleanup fixture).
- **Polish (Phase 8)**: after all stories.

### Within Each Story

- Tests first, and they must fail before the implementation tasks.
- `config.py` before `session.py`; `masking.py` before `logging.py` changes; `logging.py` and `errors.py` before `middleware.py`; models (T047) before the revision (T048).
- Tasks editing the same file run one after another: `main.py` (T013 → T023 → T041), `__main__.py` (T014 → T042), `config.py` (T007 → T028), `logging.py` (T008 → T038), `models.py` (T009 → T047), `docker-compose.yml` (T015 → T024), `Dockerfile` (T006 → T030), `tests/integration/conftest.py` (T017 → T046).

### Parallel Opportunities

- Setup: T003, T004, T005 together after T001 and T002.
- Foundational: T008, T009, T011 and T016 together after T007.
- Every story's test tasks marked [P] together.
- US3: T037 and T039 together.
- After Foundational, US1, US2, US3 and US4 can proceed in parallel.
- Polish: T054, T055, T056 together.

---

## Parallel Example: User Story 3

```text
# Write the tests together:
Task: "T032 Write tests/unit/test_masking.py"
Task: "T033 Write tests/unit/test_log_format.py"
Task: "T034 Write tests/unit/test_log_files.py"
Task: "T035 Write tests/unit/test_request_context.py"
Task: "T036 Write tests/unit/test_errors.py"

# Then the two independent modules:
Task: "T037 Create backend/app/core/masking.py"
Task: "T039 Create backend/app/core/errors.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phase 1 Setup, Phase 2 Foundational.
2. Phase 3 (US1): the stack starts and reports health.
3. Stop and check quickstart sections 1 and 2.

### Incremental Delivery

1. Setup + Foundational → the stack starts.
2. US1 → health checks (MVP).
3. US2 → safe configuration.
4. US3 → request IDs, logging, masking, error shape.
5. US4 → schema and migrations.
6. US5 → coverage map and offline run.
7. Polish → static checks, documents, full quickstart.

Commit after each task or small group, with the task IDs in the message.

---

## Notes

- [P] tasks touch different files and have no dependency on unfinished tasks.
- Story labels map tasks to spec.md user stories for traceability.
- Stop at any checkpoint to check that story on its own.
- If code and a spec disagree, stop and ask the owner (constitution Principle I).

---

## Phase 9: Convergence

- [X] T059 Owner decision 2026-10-25: keep `127.0.0.1:5434:5432` in `docker-compose.yml` (5433 is taken by a local PostgreSQL install) and amend FR-021, NFR-DEP-002, plan, research, test-coverage and the Compose comment to 5434 per FR-021 (contradicts)
- [X] T060 Add the FR-021 manual check to `quickstart.md` section 1: `docker compose port db 5432` prints `127.0.0.1:5434` (never `0.0.0.0`), plus a one-line pgAdmin note (host `localhost`, port 5434); run it and confirm it matches the FR-021 row in `test-coverage.md`, which replaces the "prints nothing" check of T025 per FR-021, FR-028 (partial)
- [X] T061 [P] Update `docs/architecture.md` section 9 (`db` row, Published column: `127.0.0.1:5434` only, for local tools) and the `POSTGRES_PASSWORD` comment in `.env.example` (reachable inside Compose and on this PC's loopback only, never from other computers) per FR-021, plan: Documents to Update During Implementation (partial)
- [X] T062 [P] Set `LOG_FILE_BACKUPS = 4` in `backend/app/core/logging.py` so `backend.log` plus its backups make 5 files, update `backend/tests/unit/test_log_files.py` (`backupCount == 4`) and `contracts/log-format.md` ("10 MB per file, 5 files in total") per FR-010 (contradicts)
