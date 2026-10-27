# CLAUDE.md

Agentic Chat Assistant: a ChatGPT-style web chat with an agentic backend loop, visible thinking, compaction and admin-managed
users. Angular front end, FastAPI + LangGraph backend, PostgreSQL, a configurable model provider (OpenAI, Claude, Ollama, others), Docker Compose. Owner: Farhan Naeem.

## Read in this order at the start of a session
1. `docs/status.md`: where we are and the next step
2. `docs/roadmap.md`: the current phase and its small milestones (BE-xx, FE-xx, X-xx) only
3. The active feature folder `specs/NNN-.../`: `spec.md`, `plan.md`, `tasks.md`
4. Only when the task touches them: `docs/srs.md` (requirements and business rules), `docs/architecture.md`, `docs/ui/`
5. `.specify/memory/constitution.md`: read last, but its rules always apply and override everything above

The `project-context` skill does this (start mode) and the end-of-session update (wrap-up mode).

## How we work
- Spec-driven: requirement, then spec, then plan, then tasks, then code and tests. Use Spec Kit commands for features.
- The documents are the source of truth. Do not invent requirements. If code and a spec disagree, stop and ask.
- Every spec and task cites requirement IDs (FR-, NFR-, BR-). Keep one place for each fact and link to it.
- Work one feature at a time. Read and approve each generated spec, plan and tasks file before the next step.
- Before finishing a task, update `docs/status.md`.
- When you add, remove or change an API route (path, method, request, response, error code or event), update the Postman collection in `postman/` in the same feature: description, saved examples and tests (constitution Principle X, NFR-MNT-009).

## Code style: simple first (very important)
- Keep code and architecture as simple as possible. Do not add a layer, pattern, abstraction or dependency unless the current task needs it.
- Use modern language features that make code shorter and still clear: comprehensions, dataclasses or Pydantic models, `match`, f-strings, async/await, Angular signals and built-in control flow.
- No clever one-liners, metaprogramming or deep nesting. Small functions, clear names, early returns, full type hints (Python) and strict types (TypeScript).
- The owner comes from C#. If you use a construct a C# developer would not recognise, add a one-line comment saying what it is.
- If a plan needs more structure than the feature obviously requires, say why in the plan.

## Non-negotiables (also in the constitution)
- The model provider is chosen by `LLM_PROVIDER` (openai, anthropic, ollama, fake). Automated tests use `fake` by default and never spend credits. Logic that needs no model is tested without one.
- At INFO and above, logs never contain message text, prompts or model output. `LOG_LEVEL=DEBUG` logs everything except secrets. Passwords, tokens, cookies, invite links and API keys are masked at every level.
- Every data query is scoped to the logged-in user. Admin routes check the role on the server.
- No secrets in code, images or git. Configuration comes from environment variables.
- Conversation state lives in our own tables (BR-006). Plain CSS tokens, no UI framework.

## Commands
- Design: Stitch is connected over MCP (`.mcp.json`). Project and screens: `docs/ui/stitch-designs.md`. Fetch the screen a spec implements; tokens come from `docs/ui/design-system.md`. No mobile in v1.
- Run everything: `docker compose up --build` then open http://localhost:8090 (needs a local `.env`, git-ignored, never committed; keys are listed in the features' `contracts/configuration.md`)
- Backend tests: `docker compose run --rm app pytest` (rebuild with `docker compose build app` after code changes, or mount the source: `docker compose run --rm -v ./backend:/app app pytest`)
- Backend lint and types: `docker compose run --rm app sh -c "ruff check . && ruff format --check . && mypy"`
- New migration: change `backend/app/db/models.py`, then `docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id NNNN -m "short name"`, then review the generated file by hand
- Frontend tests and lint: see `frontend/README.md` (once feature 002 exists)

## Layout
`docs/` project documents, `specs/` feature specs, `backend/`, `frontend/`, `tests/` end-to-end, `.specify/` Spec Kit.
Later: `backend/CLAUDE.md` and `frontend/CLAUDE.md` for stack-specific rules. They must not override this file.
