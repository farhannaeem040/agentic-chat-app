# Implementation Plan: Backend Base

**Branch**: `001-backend-base` | **Date**: 2026-10-24 (amended: layered structure, SQLAlchemy and Alembic) | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-backend-base/spec.md`

## Summary

A running, tested backend skeleton with no chat logic: configuration from environment variables checked at startup, `/healthz` and `/readyz`, JSON logs with request IDs and masking, security headers and CORS, a PostgreSQL container, and Alembic migrations that create `users` (with one development user), `threads` and `messages`. One command starts it (`docker compose up --build`), one command tests it (`docker compose run --rm app pytest`).

The code is layered the way a C# developer expects: `api/` (routes, like controllers) calls `services/` (business rules, added in BE-06), which calls `db/` (SQLAlchemy 2.0 models, sessions and small query functions). SQLAlchemy plays the part of EF Core and Alembic the part of EF Migrations, kept to their plain parts: no repository classes, no unit-of-work wrapper, no lazy loading. Python's built-in `logging` with one JSON formatter, and pytest. Every choice and its rejected alternatives are in [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (constitution, CON-002)

**Primary Dependencies** (runtime):
- FastAPI and Uvicorn: web framework and server
- pydantic-settings: typed configuration
- SQLAlchemy 2.0 with its asyncio extension: ORM (`sqlalchemy[asyncio]`)
- Alembic: migrations
- psycopg 3 (`psycopg[binary]`): PostgreSQL driver, one driver for both the async app and the sync migration and test code

**Dev dependencies**: pytest, httpx (required by FastAPI's test client), ruff (lint and format), mypy (type check; SQLAlchemy 2.0's `Mapped[...]` types need no plugin).

Versions are pinned exactly in `requirements.txt` and `requirements-dev.txt` at implementation time, using the latest stable release.

**Storage**: PostgreSQL 16 (`postgres:16-alpine`, architecture.md section 9)

**Testing**: pytest. Unit tests need nothing; integration tests use a separate `<POSTGRES_DB>_test` database on the Compose database server, migrated with Alembic (FR-027).

**Target Platform**: Linux containers via Docker Compose, developed on Windows 11 with Docker Desktop

**Project Type**: Web service (backend of a web application; the frontend is a separate feature)

**Performance Goals**: `/healthz` answers without I/O; `/readyz` answers within 2 seconds even when the database is down (2-second timeout), which meets SC-002 (10 seconds).

**Constraints**: offline and free tests (NFR-TST-001); no content in logs at INFO (Principle III); no secrets in code or images (Principle V); simple and readable for a C# developer (Principle IX).

**Scale/Scope**: one developer, one backend container, three tables, two endpoints.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|-----------|-------|--------|
| I. Spec First | Spec approved and clarified; every plan item cites FR-0xx from the spec, which cite NFR/BR IDs | Pass |
| II. Configurable, Cheap Model Use | No model code in this feature. Tests need no model, no key and no network | Pass (nothing to configure yet) |
| III. Logging by Level | INFO logs carry lengths, never bodies; DEBUG adds detail with a startup warning and is refused in production; masking runs on every line at every level, including SQLAlchemy and Alembic lines | Pass |
| IV. User Isolation and Role Checks | No user-owned data is queried or exposed yet. Rule fixed now for BE-06 onward: every query function for user-owned data takes the user ID as a parameter and filters by it; a missing row and another user's row both return `None` (not-found). No admin routes | Pass (applies from BE-06) |
| V. No Secrets in Code, Images or Git | All config from environment; Alembic reads the database URL from `Settings`, not from `alembic.ini`; `.env` git-ignored; `.dockerignore` excludes `.env`; `.env.example` lists every key | Pass |
| VI. Single Source of Truth | Conversation tables are ours; no LangGraph or checkpointer | Pass |
| VII. Simple Front End | No frontend in this feature | N/A |
| VIII. Small, Reviewable Changes | Three milestones split into small tasks, each with tests | Pass |
| IX. Simple and Readable Above All | The ORM, Alembic and the services layer add structure. They are justified in Complexity Tracking below, kept to their plain parts, and `services/` is not created until it has a rule. Every unfamiliar construct gets a one-line comment (table below) | Pass with justification |

**Post-design re-check (after Phase 1)**: still Pass. The design adds nothing beyond the Complexity Tracking table.

## Layer Rules

```text
api/  ──calls──>  services/  ──calls──>  db/
routes only       business rules         models, sessions, query functions
(like controllers) (from BE-06)          (like DbContext + entities + queries)
```

1. `api/` holds FastAPI routes only: read the request, call a service, shape the response. It never imports `sqlalchemy` and never opens a session.
2. `services/` holds business rules as plain async functions. A service opens a session (`async with new_session() as session:`), calls `db` query functions, and commits. It never builds queries or writes SQL, and never imports `sqlalchemy` directly.
3. `db/` holds the models, the engine and session factory, and small query functions such as `get_thread(session, user_id, thread_id)`. All SQL and `select(...)` code lives here.
4. Every query function on user-owned data takes the user ID as a parameter and filters by it (Principle IV). This starts with the first query function in BE-06.
5. **One exception, operational not business**: `/readyz` in `api/health.py` calls `db.session.ping_database()` directly. A readiness ping has no business rule, and creating `services/` only to forward one call would be an empty layer. The exception is named in the layer test so it cannot spread.
6. A unit test (`tests/unit/test_layers.py`) reads the imports of every file in `api/` and `services/` and fails if one imports `sqlalchemy`, or if `api/` imports `app.db` anywhere other than the exception above.

## Key Decisions (details and alternatives in research.md)

1. **Layout**: `backend/app/` with `api/`, `db/` and `core/` now; `services/` arrives in BE-06 with the first rule. Alembic files sit in `backend/migrations/`. (R1)
2. **ORM**: SQLAlchemy 2.0, async engine and `AsyncSession` for the running app, typed models with `Mapped[...]`. Every relationship uses `lazy="raise"`, so touching an unloaded relationship throws instead of quietly running a query; related rows are loaded explicitly with `selectinload(...)`, like `.Include()` in EF Core. Sessions use `expire_on_commit=False` so objects stay usable after commit, as EF entities do after `SaveChanges`. (R2)
3. **Sessions**: `db/session.py` creates one engine and one session factory at startup (like a `DbContext` factory registered once). `new_session()` gives a session for one business operation; the service that opened it commits. No repository classes, no unit-of-work wrapper; the session already is the unit of work. (R2)
4. **Migrations**: Alembic with readable revision IDs (`0001`, `0002`, ...). New migrations are autogenerated from the models and then reviewed by hand, like `dotnet ef migrations add`; startup runs the equivalent of `dotnet ef database update` (`alembic upgrade head`). `env.py` is the short synchronous version and takes the URL from `Settings`. (R3)
5. **Startup**: `python -m app` runs `app/__main__.py`, which reads top to bottom like `Program.cs`. `main()` only loads settings (exit with a clear list of bad keys) and calls `sys.exit(run(settings))`. `run(settings) -> int` does the rest and returns an exit code, so tests can call it: set up logging → warn if DEBUG → wait for the database (up to `DB_STARTUP_WAIT_SECONDS`; on timeout log ERROR `database unreachable` and return 1) → `alembic upgrade head` (on failure return 1 after the ERROR `migration failed` line) → start Uvicorn → return 0. Nothing is served until migrations succeed (FR-001, FR-015, FR-023). (R4)
6. **Configuration**: one `Settings` class (pydantic-settings, like `IOptions<T>` with data annotations). Required: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`. The error message lists key names and the rule broken, never the value. `LOG_LEVEL=DEBUG` with `APP_ENV=production` is a validation error. See [contracts/configuration.md](contracts/configuration.md). (R4)
7. **Logging**: built-in `logging` plus one JSON formatter. The request ID lives in a `ContextVar` (Python's `AsyncLocal<T>`). Masking happens in the formatter, so no line can skip it, including SQLAlchemy and Alembic lines. SQL statement logging stays off at every level, including DEBUG. See [contracts/log-format.md](contracts/log-format.md). (R5)
8. **Request pipeline**: one small ASGI middleware applies to every response: request ID in and out, security headers, the request log line (and DEBUG detail), and turning an unhandled exception into a logged 500 with the generic error body. FastAPI's `CORSMiddleware` sits inside it. Exception handlers turn 404, 405 and 422 into the same error shape. (R6)
9. **Response shapes**: `/healthz` → `{"status": "ok"}`; `/readyz` → `{"status": "ready", "checks": {"database": "ok"}}` or 503 with `not_ready`; every error → `{"error": {"code", "message", "request_id"}}`. See [contracts/http-api.md](contracts/http-api.md). (R7)
10. **Tests**: `tests/unit/` (no database) and `tests/integration/` (separate test database, migrated once per run with `alembic upgrade head`; tables emptied after each test except the development user). Schema tests use a synchronous `Session` on the same models, which avoids event-loop clashes with the test client. (R8)
11. **Compose**: `db` (postgres 16, named volume `pgdata`, `pg_isready` health check, port published on 127.0.0.1:5434 only) and `app` (root `Dockerfile`, port `${WEB_PORT:-8090}` → 8000, health check on `/readyz`, starts after `db` is healthy, container log rotation 10 MB × 5). (R9)

## Python Constructs a C# Developer Will Meet

Each gets a one-line comment where it first appears in code.

| Python | Closest C# idea |
|--------|-----------------|
| `pydantic_settings.BaseSettings` | `IOptions<T>` bound from configuration, with DataAnnotations validation |
| `contextvars.ContextVar` | `AsyncLocal<T>` |
| FastAPI `lifespan` (async context manager) | `IHostedService.StartAsync` / `StopAsync` |
| ASGI middleware `(scope, receive, send)` | ASP.NET Core middleware with `next(context)` |
| `class Base(DeclarativeBase)` | The model part of a `DbContext`: entity classes register on it |
| `id: Mapped[uuid.UUID] = mapped_column(primary_key=True)` | An entity property plus its fluent-API configuration on one line |
| `relationship(lazy="raise")` | A navigation property with lazy loading off; accessing it unloaded throws |
| `select(Thread).options(selectinload(Thread.messages))` | `db.Threads.Include(t => t.Messages)` |
| `AsyncSession` and `await session.commit()` | `DbContext` and `await SaveChangesAsync()` |
| `async with new_session() as session:` | `await using var db = factory.CreateDbContext();` |
| `expire_on_commit=False` | Entities stay readable after save, as in EF |
| `alembic revision --autogenerate --rev-id 0002 -m "..."` | `dotnet ef migrations add ...` |
| `alembic upgrade head` | `dotnet ef database update` |
| `@dataclass(frozen=True)` | `record` |
| pytest fixture with `yield` | xUnit class fixture: code before `yield` is setup, after is teardown |
| `Literal["development", "production"]` | an enum restricted to those string values |

## Project Structure

### Documentation (this feature)

```text
specs/001-backend-base/
├── plan.md              # This file
├── research.md          # Decisions, rationale, alternatives
├── data-model.md        # Models, tables, constraints, development user
├── quickstart.md        # How to run and verify each user story
├── contracts/
│   ├── http-api.md      # /healthz, /readyz, error shape, headers
│   ├── log-format.md    # JSON log line fields, levels, masking
│   └── configuration.md # Environment variables and validation rules
├── tasks.md             # Created by /speckit-tasks
└── test-coverage.md     # FR-001 to FR-028 mapped to tests or manual checks (T052)
```

### Source Code (repository root)

```text
Dockerfile                  # backend image (X-01 adds the Angular build stage in front)
.dockerignore               # keeps .env, .git, frontend/node_modules out of the image
docker-compose.yml          # db + app
.env.example                # every key, with comments (updated)

backend/
├── alembic.ini             # Alembic settings only: script location, file name template. No URL, no logging config
├── app/
│   ├── __init__.py
│   ├── __main__.py         # entry point: python -m app (reads like Program.cs); main() and run(settings) -> exit code
│   ├── main.py             # create_app(settings): FastAPI app, middleware, routers, lifespan
│   ├── api/                # routes only (like controllers)
│   │   ├── __init__.py
│   │   └── health.py       # /healthz, /readyz (also under /api/v1)
│   ├── core/               # cross-cutting: config, logging, masking, middleware, errors
│   │   ├── __init__.py
│   │   ├── config.py       # Settings, load_settings(), APP_VERSION
│   │   ├── logging.py      # JSON formatter, setup_logging(), request_id ContextVar, security logger
│   │   ├── masking.py      # mask_data(), scrub_text()
│   │   ├── middleware.py   # RequestContextMiddleware (ID, headers, request log, crash → 500)
│   │   └── errors.py       # error_body(), handlers for 404/405/422
│   └── db/                 # everything that touches the database
│       ├── __init__.py
│       ├── models.py       # Base, User, Thread, Message, DEV_USER_ID
│       ├── session.py      # init_engine(), dispose_engine(), new_session(), ping_database(), wait_for_database()
│       └── migrate.py      # run_migrations(settings): alembic upgrade head
├── migrations/             # Alembic
│   ├── env.py              # short synchronous version; URL from Settings; target_metadata = Base.metadata
│   ├── script.py.mako      # template for new revision files
│   └── versions/
│       └── 0001_initial.py # users (+ development user), threads, messages
├── tests/
│   ├── conftest.py         # settings for tests, test database fixture, log capture
│   ├── unit/               # config, masking, log format, request ID rules, layer rules: no database
│   └── integration/        # health, readiness, errors, headers, CORS, migrations, schema rules
├── requirements.txt        # runtime dependencies, pinned
├── requirements-dev.txt    # -r requirements.txt + pytest, httpx, ruff, mypy
└── pyproject.toml          # tool settings only (pytest, ruff, mypy); not a package
```

Added later, not in this feature: `app/services/` (BE-06, first business rule) and query modules in `app/db/` such as `threads.py` and `messages.py` (BE-06), each function taking `session` and `user_id` first.

**Structure Decision**: one backend project under `backend/`, matching architecture.md section 10, with the three layers above. Folders are created only when they have a file. The `Dockerfile` sits at the repository root because X-01 turns it into the single multi-stage image (Angular build, then Python) from architecture.md section 9.

## What We Decided NOT to Add

| Not added | Why not now | When it may come |
|-----------|-------------|------------------|
| Repository classes or a generic base repository | The session already gives add, get and query; a function per query is enough and easy to find | Not planned |
| Unit-of-work wrapper | `AsyncSession` is the unit of work; a service opens one and commits | Not planned |
| Lazy loading | Hidden queries and async errors; `lazy="raise"` makes every load explicit | Not planned |
| Empty `services/` package | No business rule exists yet | BE-06 |
| Relationships nobody uses (for example `User.threads`) | Would invite loading every thread of a user; added when a query needs it | When needed |
| Dependency-injection container | `Depends` covers settings; the engine and session factory are created once at startup | Not planned |
| Async Alembic `env.py` | Migrations run once before the server starts; the sync version is shorter | Not planned |
| Down-migration workflow | Fixes are new forward migrations. Alembic still writes a `downgrade()` for each file; it is kept as generated but not run or tested | If ever needed for a rollback |
| Separate DTO and mapping layer | Pydantic response models in `api/` are enough; no AutoMapper-style mapping | Not planned |
| structlog or python-json-logger | One ~30-line formatter on the built-in `logging` is enough and familiar | Not planned |
| Swagger UI and ReDoc | They load scripts from a CDN, which the strict CSP blocks; no API worth browsing yet. `/openapi.json` stays on in `development` only | When chat endpoints exist, with a CSP exception for `/docs` in development |
| Restart policy in Compose | A failed migration or config error should stop visibly, not loop | Production deployment (later) |
| Separate test image or multi-stage dev/prod targets | One image with dev tools keeps the one-command test run simple; there is no production deployment yet | X-01 or production deployment |
| Network blocker in tests (pytest-socket) | Tests only reach the Compose database; nothing calls out | When provider code exists (BE-04), if needed |
| pytest-asyncio | This feature's tests are synchronous. If BE-06 needs async tests, the anyio plugin that FastAPI already installs is used first | BE-06, only if needed |
| Indexes beyond keys and unique constraints | No queries yet to tune | With the queries that need them (BE-06, Recents) |
| `pyproject.toml` packaging, Poetry or uv | Requirements files plus `pip install` are the most familiar and need no build backend | Not planned |
| Metrics, tracing | Not required in MS1 | MS3 (NFR-OBS-008) |

## Requirement Coverage

| Spec FR | Where |
|---------|-------|
| FR-001, FR-002 | `core/config.py`, `.env.example`, `.gitignore` (already ignores `.env`); [contracts/configuration.md](contracts/configuration.md) |
| FR-003 to FR-005 | `api/health.py`, `db/session.py`; [contracts/http-api.md](contracts/http-api.md) |
| FR-006, FR-007 | `core/middleware.py` (headers), `main.py` (CORSMiddleware) |
| FR-008 | Layer Rules above, enforced by `tests/unit/test_layers.py` |
| FR-009 to FR-018 | `core/logging.py`, `core/masking.py`, `core/middleware.py`, `core/errors.py`; [contracts/log-format.md](contracts/log-format.md) |
| FR-019 to FR-022 | `docker-compose.yml`, `Dockerfile` |
| FR-023 to FR-026 | `db/models.py`, `db/migrate.py`, `migrations/versions/0001_initial.py`, `__main__.py` (`run()` returns 1 on a failed migration or unreachable database); [data-model.md](data-model.md) |
| FR-027, FR-028 | `tests/`; manual checks in [quickstart.md](quickstart.md) |

## Documents to Update During Implementation

- `docs/architecture.md`: record the layers and their rules, SQLAlchemy and Alembic, the error response shape and the backend layout (NFR-MNT-005). Section 10's layout line becomes `app/ api, services, db, core` (and `agent` later), replacing `domain`.
- `CLAUDE.md` Commands section and `README.md`: run, test and "new migration" commands.
- `.env.example`: add `POSTGRES_HOST`, `POSTGRES_PORT`, `DB_STARTUP_WAIT_SECONDS` with comments (FR-002).

## Complexity Tracking

| Added structure | Why needed | Simpler alternative rejected because |
|-----------------|------------|--------------------------------------|
| SQLAlchemy 2.0 ORM | The owner reads and maintains the code and knows EF Core; typed models make the schema visible in Python and checked by mypy; later features (threads, messages, usage, admin) share these models | Plain SQL with psycopg was the first plan. The owner chose the ORM for familiarity and typed models (amendment 2026-10-24) |
| Alembic | Versioned, reviewed migrations generated from the models, the same workflow as EF Migrations; no home-made runner to maintain | A ~40-line SQL-file runner: less familiar to the owner, and it would have to be written and tested by us |
| `services/` layer (from BE-06) | Keeps business rules out of routes and SQL out of rules, so each can be tested and reviewed alone (NFR-MNT-002) | Routes calling query functions directly: rules would spread into routes as features grow. The folder is still not created until it has a rule |
