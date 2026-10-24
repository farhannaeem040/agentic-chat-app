# Agentic Chat Assistant

A ChatGPT-style chat application with streamed answers, visible thinking and tool steps, saved conversations, automatic
compaction of long chats, and admin-managed users.

**Stack:** Angular, FastAPI with LangGraph, PostgreSQL, a configurable model provider, Docker Compose.

## Status

Planning and documentation are complete. Implementation has not started. See [docs/status.md](docs/status.md).

## Run (once the first feature is built)

```
cp .env.example .env        # fill in POSTGRES_PASSWORD and JWT_SECRET
docker compose up --build   # open http://localhost:8080
```

Choose the model with `LLM_PROVIDER` in `.env`: `ollama` (free, runs on your laptop through [Ollama](https://ollama.com)), `openai` or `anthropic` (Claude), each needing its API key, or `fake` (scripted, no model). Other providers are added in configuration.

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
| 9 | [.specify/memory/constitution.md](.specify/memory/constitution.md) | The nine rules everything must follow |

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
| [CLAUDE.md](CLAUDE.md) | Instructions for Claude Code |
