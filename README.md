# Agentic Chat Assistant

A ChatGPT-style chat application with streamed answers, visible thinking and tool steps, saved conversations, automatic
compaction of long chats, and admin-managed users.

**Stack:** Angular, FastAPI with LangGraph, PostgreSQL, a configurable model provider, Docker Compose.

## Status

The backend base (feature 001) is built: configuration, health checks, JSON logs with request IDs and masking, PostgreSQL
with migrations. No chat yet. See [docs/status.md](docs/status.md).

## Run

Needs Docker Desktop and a local `.env` in the repository root (git-ignored, never committed). Every key, its default
and its rule are listed in [001 configuration](specs/001-backend-base/contracts/configuration.md) and
[002 configuration](specs/002-model-and-stream/contracts/configuration.md).

```
docker compose up --build         # db starts first, then app; API on http://localhost:8090
curl http://localhost:8090/readyz # {"status":"ready","checks":{"database":"ok"}}
```

| Task | Command |
|------|---------|
| Run the tests (offline, free, separate test database) | `docker compose run --rm app pytest` |
| Lint, format check and types | `docker compose run --rm app sh -c "ruff check . && ruff format --check . && mypy"` |
| New migration after changing `backend/app/db/models.py` | `docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id NNNN -m "short name"`, then review the file |
| Look at the database | `docker compose exec db psql -U chatapp -d chatapp` |

Rebuild the image (`docker compose build app`) after changing backend code, dependencies or the Dockerfile; tests run
against the built image. More checks per user story: [specs/001-backend-base/quickstart.md](specs/001-backend-base/quickstart.md).

Choose the model with `LLM_PROVIDER` in `.env`: `ollama` (free, runs on your laptop through [Ollama](https://ollama.com)), `openai` or `anthropic` (Claude), each needing its API key, or `fake` (scripted, no model). Other providers are added in configuration.

### Try the API in Postman

1. In Postman, choose **Import** and pick both files in [postman/](postman/): `agentic-chat-app.postman_collection.json`
   and `local.postman_environment.json`.
2. Select the **local** environment (top right). It points at `http://localhost:8090` and holds no secrets.
3. Run the requests in the **Chat** folder in order: the first send saves the new thread's ID for the others.
   The chat answer is Server-Sent Events (`run_started`, `text_delta`, `done` or `error`).

## Documentation

### Reading order for a person (about 1 hour)

| # | Read | Why |
|---|------|-----|
| 1 | This README | What it is and how to run it |
| 2 | [docs/product-brief.md](docs/product-brief.md) | Why it exists, who uses it, goals and non-goals |
| 3 | [docs/roadmap.md](docs/roadmap.md) | The four phases, their small BE/FE/X milestones and what "done" means for each |
| 4 | [docs/status.md](docs/status.md) | Where the project is now and the next step |
| 5 | [docs/srs.md](docs/srs.md) | Software Requirements Specification: everything the system must do, plus the shared business rules. Skim first, then use as a lookup |
| 6 | [docs/architecture.md](docs/architecture.md) | System picture, message lifecycle, data model, API, deployment |
| 7 | [docs/ui/design-system.md](docs/ui/design-system.md) | Only when working on the interface |
| 8 | `specs/NNN-.../` | The active feature: `spec.md`, then `plan.md`, then `tasks.md` |
| 9 | [.specify/memory/constitution.md](.specify/memory/constitution.md) | The ten rules everything must follow |

The pattern: why, then what and when, then how, then the details. The constitution comes last because it draws on every document above, and it overrides them if they disagree.

### Reading order for Claude Code

At the start of a session: `docs/status.md`, the current phase and its small milestones in `docs/roadmap.md`, the active `specs/NNN-.../` folder,
then only the other documents the task touches, and the constitution last. Its rules always apply. See [CLAUDE.md](CLAUDE.md) and the `project-context` skill.

### All documents

In reading order.

| Document | What it is |
|----------|-----------|
| [docs/product-brief.md](docs/product-brief.md) | What we are building and why |
| [docs/roadmap.md](docs/roadmap.md) | Phases, small milestones and exit criteria |
| [docs/status.md](docs/status.md) | Current state |
| [docs/srs.md](docs/srs.md) | Software Requirements Specification: requirements and business rules |
| [docs/architecture.md](docs/architecture.md) | High-level design, data model, API, deployment |
| [docs/ui/](docs/ui/design-system.md) | Design system and wireframe references |
| `specs/` | One folder per feature (Spec Kit) |
| [.specify/memory/constitution.md](.specify/memory/constitution.md) | The rules everything must follow |
| [postman/](postman/) | Postman collection of every API route, with descriptions, saved examples and tests, plus the `local` environment. Kept in step with the code (constitution Principle X) |
| [CLAUDE.md](CLAUDE.md) | Instructions for Claude Code |
