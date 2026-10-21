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
