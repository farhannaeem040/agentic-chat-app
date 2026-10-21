# Decisions log

Append-only. Newest at the bottom. Each entry: ID, date, decision, alternatives considered, reason. If a decision is
reversed, add a new entry that refers to the old one. Do not edit old entries.

Parent: [product brief](product-brief.md)

### D-001 (2026-10-19) PostgreSQL from day one
**Decision:** Use PostgreSQL for all application data, including in development.
**Alternatives:** SQLite for v1.
**Reason:** Avoids a migration later, supports concurrent runs, and the Compose setup makes it free to run.

### D-002 (2026-10-19) Own tables as source of truth, no LangGraph checkpointer
**Decision:** Conversation state lives in our own tables. The graph is rebuilt per turn.
**Alternatives:** LangGraph checkpointer as the store.
**Reason:** One source of truth for the UI and the model, simple compaction and deletion, no state duplicated between a checkpoint and the messages table.

### D-003 (2026-10-19) Plain CSS tokens, no UI framework
**Decision:** One shared `styles.css` with custom properties from the Sentinel design system. `@angular/cdk` is allowed for behavior.
**Alternatives:** Tailwind, Angular Material.
**Reason:** Matches the owner's existing app and keeps the design easy to restyle.

### D-004 (2026-10-19) Admin-managed users with one-time invite links
**Decision:** No self-registration. Admins create users, and each user sets their own password through a single-use invite link shown once.
**Alternatives:** Email allowlist with self sign-up. Temporary passwords.
**Reason:** Closed system with no email service. Temporary passwords would be known to the admin.
**Status:** Accepted by owner, 2026-10-21.

### D-005 (2026-10-19) Fake model by default
**Status:** Superseded by D-013, then D-016. `fake` exists again, as one provider chosen by `LLM_PROVIDER` (D-016).
**Decision:** `LLM_MODE=fake` is the default and tests never call OpenAI.
**Reason:** Development and CI cost nothing, and results are repeatable.

### D-006 (2026-10-19) Reasoning summaries only, never raw chain-of-thought
**Decision:** The thinking panel shows the provider's reasoning summary and tool steps.
**Reason:** Raw chain-of-thought is not exposed by the provider, and storing it is unnecessary risk.

### D-007 (2026-10-19) Admins cannot read other users' chats
**Decision:** Admins manage accounts and budgets only.
**Reason:** Privacy by design, and a smaller attack surface.
**Status:** Accepted by owner, 2026-10-21.

### D-008 (2026-10-21) No long-term memory in v1
**Decision:** Only short-term memory (thread history plus compaction) is in v1.
**Reason:** Owner decision. Keeps v1 smaller. Listed under later ideas.

### D-009 (2026-10-21) No nginx in v1: FastAPI serves the Angular build
**Decision:** Two containers (db and app). The app serves the built Angular files and the API from one origin. nginx can be added later in front of the app.
**Alternatives:** Three containers with an nginx front end.
**Reason:** Fewer moving parts for v1. One origin is kept, so cookie and CORS behavior does not change when a proxy is added.

### D-010 (2026-10-19) Logging in browser and server, never message content
**Decision:** Structured logs on both sides, joined by a request ID, with client warnings and errors shipped to the backend.
**Reason:** Needed for diagnosis. Message content stays out of logs for privacy (NFR-OBS-005).

### D-011 (2026-10-21) Spec Kit with a `docs/` parent layer
**Decision:** Use Spec Kit for features. Keep project-level documents in `docs/` (brief, requirements, business rules, architecture, roadmap, status, decisions). The constitution stays in `.specify/memory/`.
**Reason:** Spec Kit is feature-centric and has no home for project-level context.

### D-012 (2026-10-21) Simplicity and readability above everything
**Decision:** Code and architecture are kept as simple as possible, using modern language features to cut lines only when the result stays easy to read. The reader is a developer with a C# background.
**Alternatives:** Layered or pattern-heavy design up front. Dense, clever one-liners.
**Reason:** The owner has to read, review and maintain everything the agent writes. Extra layers and clever code make that harder.
**Where it applies:** constitution (principle), CLAUDE.md (reminder), NFR-MNT-006 and NFR-MNT-007. Layers named in architecture.md are folders, not frameworks, and are trimmed during planning if they add nothing.

### D-013 (2026-10-21) No fake LLM: use a cheap real model for development and tests
**Status:** Superseded by D-016 and D-017.
**Decision:** There is no fake model mode. One `LLMClient` talks to any OpenAI-compatible endpoint, and development and tests use the cheapest model that supports structured output. Logic that needs no model (budgets, limits, access control, compaction rules) is tested without one. Supersedes D-005.
**Alternatives:** Scripted fake model.
**Reason:** Owner decision: one less code path to maintain, and behavior matches the real model.
**Consequences:** Tests that call a model cost a little and need a key. Keep them few, with temperature 0, structured output and low token caps. A cheaper non-OpenAI model may not return reasoning summaries, in which case the thinking panel shows tool steps and "Working" (FR-THK-006).

### D-014 (2026-10-21) DEBUG log level prints everything except secrets
**Decision:** `LOG_LEVEL=DEBUG` logs full detail including message text, prompts, model output and tool inputs and results. INFO and above never log content. Passwords, tokens, cookies, invite links and API keys are masked at every level. A startup warning shows when DEBUG is on. Refines D-010.
**Reason:** Owner wants full visibility when debugging. Masking secrets even in DEBUG avoids leaking credentials into log files.

### D-015 (2026-10-21) Free local model by default for development and tests
**Status:** Superseded by D-016 and D-017. Ollama remains one of the providers.
**Decision:** The default model endpoint is a local Ollama server on the laptop (OpenAI-compatible API). Hosted models such as OpenAI are selected by changing `LLM_BASE_URL`, `LLM_API_KEY` and `models.yaml`. Refines D-013.
**Alternatives:** Cheapest hosted model.
**Reason:** Owner decision: free and offline.
**Consequences:** Small local models are weaker at tool calling and follow instructions less reliably, so tests assert on structured output and tool-call shape, not exact wording. Reasoning output differs from OpenAI's reasoning summaries, so the thinking panel may fall back to tool steps and "Working" (FR-THK-006). Real-model behavior (reasoning summaries, quality) is checked against a hosted model before MS3 is signed off. Docker reaches the host model at `host.docker.internal`.

### D-016 (2026-10-21) Provider chosen by configuration: openai, ollama or fake
**Decision:** `LLM_PROVIDER` selects the model provider. `openai` and `ollama` share one OpenAI-compatible client, `fake` is a small scripted client. Any other OpenAI-compatible model is added in `models.yaml` with no code. A provider with a different API needs one new client class. Supersedes D-013 and D-015 where they say there is no fake or that Ollama is the only default.
**Alternatives:** Only a local model. Only a hosted model. A plugin system for providers.
**Reason:** Owner decision. Ollama gives free daily development, `fake` gives free deterministic automated tests, `openai` gives real quality, and future models only need configuration. A plugin system is not needed (D-012).
**Consequences:** Provider capabilities differ (for example reasoning summaries), so each entry declares them and the thinking panel falls back when a provider has none (FR-THK-006). The fake client is a small piece of code to maintain.

### D-017 (2026-10-21) Model access through LangChain chat models, not our own client
**Decision:** Use LangChain chat models (`init_chat_model`-style) for every provider: OpenAI, Anthropic Claude, Ollama and others, plus LangChain's scripted fake chat model for `fake`. Provider and model names live in `models.yaml`. Refines D-016, which assumed one OpenAI-compatible client of our own.
**Alternatives:** Own `LLMClient` with an OpenAI-compatible implementation. Anthropic's OpenAI-compatibility layer for Claude.
**Reason:** Owner wants any model, including Claude, to be usable. LangChain already gives all providers the same streaming, tool-calling and structured-output interface and we already use LangGraph, so there is less code to write and maintain (D-012).
**Consequences:** Each provider needs its LangChain package. Reasoning output differs by provider and is normalized in one place. Provider-specific features are limited to what LangChain exposes.
