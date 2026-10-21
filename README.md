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
| 3 | [docs/roadmap.md](docs/roadmap.md) | The four milestones and what "done" means for each |
| 4 | [docs/status.md](docs/status.md) | Where the project is now and the next step |
| 5 | [.specify/memory/constitution.md](.specify/memory/constitution.md) | The nine rules everything must follow |
| 6 | [docs/architecture.md](docs/architecture.md) | System picture, message lifecycle, data model, API, deployment |
| 7 | [docs/requirements.md](docs/requirements.md) | Everything the system must do. Skim first, then use as a lookup |
| 8 | [docs/business-rules.md](docs/business-rules.md) | The shared rules, such as admin privacy and one run per thread |
| 9 | [docs/decisions.md](docs/decisions.md) | Why choices were made, so they are not reopened |
| 10 | [docs/ui/design-system.md](docs/ui/design-system.md) | Only when working on the interface |
| 11 | `specs/NNN-.../` | The active feature: `spec.md`, then `plan.md`, then `tasks.md` |

The pattern: why, then what and when, then how, then the rules, then the details.

### Reading order for Claude Code

At the start of a session: `docs/status.md`, the current milestone in `docs/roadmap.md`, the active `specs/NNN-.../` folder,
the constitution, and then only the other documents the task touches. See [CLAUDE.md](CLAUDE.md) and the `project-context` skill.

### All documents

| Document | What it is |
|----------|-----------|
| [docs/product-brief.md](docs/product-brief.md) | What we are building and why |
| [docs/requirements.md](docs/requirements.md) | Functional and non-functional requirements |
| [docs/business-rules.md](docs/business-rules.md) | Shared rules |
| [docs/architecture.md](docs/architecture.md) | High-level design, data model, API, deployment |
| [docs/roadmap.md](docs/roadmap.md) | Milestones and exit criteria |
| [docs/status.md](docs/status.md) | Current state |
| [docs/decisions.md](docs/decisions.md) | Decision log |
| [docs/ui/](docs/ui/design-system.md) | Design system and wireframe references |
| `specs/` | One folder per feature (Spec Kit) |
| [CLAUDE.md](CLAUDE.md) | Instructions for Claude Code |
