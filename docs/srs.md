# Software Requirements Specification (SRS): Agentic Chat Assistant, v1

| Field | Value |
|-------|-------|
| Document ID | SRS-CHAT-001 |
| Version | 0.1 (Draft for review) |
| Date | 2026-10-21 |
| Owner | Farhan Naeem |
| Status | Draft. Items still open or proposed in §12 await confirmation. |
| Related documents | [Product brief](product-brief.md), [Architecture](architecture.md), [Roadmap](roadmap.md), design system under [ui/](ui/design-system.md). Feature specs live in `specs/` (Spec Kit). |

**How to read this document:** it is a reference, not a story. Read §1 and §2 first, then §10 (out of scope). Use the rest by looking up an ID (for example FR-CHT-009) or by section when working on a feature. Business rules are in §5, the roadmap mapping is in §8.

Priority key: **Must** (v1 is incomplete without it), **Should** (expected in v1, may slip), **Could** (nice to have).
Milestone key: **MS1** to **MS4** are the delivery phases: **MS1** streaming chat with the base in place, **MS2** login, administration and saved threads, **MS3** agent loop, thinking display and cost controls, **MS4** compaction. Each phase is split into small milestones (BE-xx backend, FE-xx frontend, X-xx cross) in [roadmap.md](roadmap.md).
Numeric values (timeouts, limits, thresholds) are initial defaults and shall be configurable unless stated otherwise.

---

## 1. Introduction

### 1.1 Purpose

This document specifies the functional and non-functional requirements for version 1 of the Agentic Chat Assistant, a ChatGPT-style web application with an agentic backend loop, visible thinking, conversation compaction, and administrator-managed users.

### 1.2 Scope

In scope: authentication, administrator user management, conversation threads, streamed answers, thinking and tool-step display, a small tool set, short-term memory with compaction, usage and cost controls, and the single-page application shell.

Out of scope: see §10.

### 1.3 Definitions

| Term | Meaning |
|------|---------|
| Thread | One conversation, listed under Recents. |
| Turn | One user message and the assistant's complete response to it. |
| Run | The execution of the agent loop for one turn. |
| Thinking | The model's provider-supplied reasoning summary plus system-generated tool-step labels. Raw chain-of-thought is never exposed. |
| Tool step | One call of a tool by the agent during a run. |
| Compaction | Replacing older messages in the model's context with a summary, without deleting them from storage or the UI. |
| Short-term memory | The messages and summary of the current thread. |
| Credential identifier | The unique login ID of a user, for example a username. An email address is optional. |
| Invite link | A one-time link through which a user sets their first password or a new password after a reset. |
| Stream event | One message in the server-to-browser event stream for a run. |

### 1.4 References

- [Product brief](product-brief.md): why the product exists, goals and non-goals.
- [Architecture](architecture.md): how the system is built (components, data model, API, deployment).
- [Roadmap](roadmap.md): the order of delivery, in small milestones that point back to the requirement IDs in this document.
- [Design system](ui/design-system.md): colours, typography and component rules for the interface.
- Project conventions: documentation is the source of truth, and no requirements are invented.

---

## 2. Overall Description

### 2.1 Product Perspective

A single-page Angular application talks to a Python backend (FastAPI with a LangGraph agent loop) over REST and a streamed event channel. The backend stores state in PostgreSQL and calls the configured model provider for model inference. Model provider API keys exist only on the backend.

### 2.2 User Roles

| Role | Capabilities |
|------|--------------|
| User | Use chat, manage their own threads, view their own usage. |
| Admin | Everything a User can do, plus create and manage user accounts, budgets, and view the audit log. An Admin cannot read other users' threads or messages (BR-003). |

### 2.3 Operating Environment

Local deployment with Docker Compose (two containers: the application, which serves the API and the built Angular app, and PostgreSQL). Browsers: latest two versions of Chrome, Edge, Firefox and Safari; minimum viewport width 360 px.

### 2.4 Design and Implementation Constraints

- Angular standalone components with signals; styling by shared CSS custom-property tokens and classes, with no UI framework.
- Python 3.12, FastAPI, LangGraph, SQLAlchemy 2 (async), Alembic migrations.
- Application tables are the single source of truth for conversation state (BR-006). The LangGraph checkpointer is not used in v1.
- Model access goes through LangChain chat models, so any supported provider (for example OpenAI, Anthropic Claude, Google, Ollama) or a scripted fake can be chosen by configuration.

### 2.5 Assumptions and Dependencies

| ID | Assumption |
|----|------------|
| ASM-001 | The chosen model provider returns streamed reasoning summaries for the chosen model. This differs by provider and model. **Unverified.** |
| ASM-002 | Up to 25 registered users and 10 concurrent active runs. |
| ASM-003 | v1 runs locally; there is no public internet exposure. |
| ASM-004 | The interface is English only. |
| ASM-005 | Administrators share invite links manually; no email service exists. |
| ASM-006 | The backend has outbound internet access to the chosen hosted model provider (not needed for Ollama or the fake provider). |
| ASM-007 | Daily budgets reset at 00:00 UTC. |

---

## 3. Functional Requirements

### 3.1 Authentication (AUT)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-AUT-001 | The system shall let a user log in with a credential identifier and a password. | Must | MS2 |
| FR-AUT-002 | The system shall reject invalid credentials with one generic message that does not reveal whether the identifier exists. | Must | MS2 |
| FR-AUT-003 | The system shall require an authenticated session for every route and API operation except login, invite acceptance, and health endpoints. | Must | MS2 |
| FR-AUT-004 | The system shall let a user log out, immediately revoking the server-side session so it cannot be reused. | Must | MS2 |
| FR-AUT-005 | The system shall redirect the user to login when the session expires or is revoked, and shall preserve any unsent composer draft. | Should | MS2 |
| FR-AUT-006 | The system shall prevent a disabled user from logging in and shall revoke their sessions. | Must | MS2 |
| FR-AUT-007 | The system shall let a logged-in user change their own password by supplying the current password. | Should | MS2 |

### 3.2 Administration and User Management (ADM)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-ADM-001 | The system shall provide no self-registration. The first Admin shall be created by a command-line seed using environment-supplied values. | Must | MS2 |
| FR-ADM-002 | The system shall let an Admin create a user with a unique credential identifier (case-insensitive), a display name, an optional email address, a role, and a daily token budget. | Must | MS2 |
| FR-ADM-003 | On creating a user, the system shall generate a single-use invite link, display it once with a Copy action and a one-time warning, store only a hash of its token, and expire it after 72 hours. | Must | MS2 |
| FR-ADM-004 | The system shall let an Admin regenerate the invite link of an invited user, or issue a password-reset link for an active user. Any earlier link for that user shall be invalidated. | Must | MS2 |
| FR-ADM-005 | The system shall let an invited user set their own password through the invite link, which activates the account and consumes the link. | Must | MS2 |
| FR-ADM-006 | The system shall respond to expired, used or invalid links with a generic error and no account details. | Must | MS2 |
| FR-ADM-007 | The system shall show an Admin a searchable list of users, filterable by role and status (invited, active, disabled), with last-active time, today's usage and budget. | Must | MS2 |
| FR-ADM-008 | The system shall let an Admin edit a user's display name, role and daily token budget. | Must | MS2 |
| FR-ADM-009 | The system shall let an Admin disable and re-enable a user. Disabling shall revoke the user's sessions. | Must | MS2 |
| FR-ADM-010 | The system shall let an Admin delete a user after confirmation, permanently deleting the user's threads, messages, summaries and sessions. | Must | MS2 |
| FR-ADM-011 | The system shall prevent an Admin from disabling, demoting or deleting their own account and shall always keep at least one active Admin. | Must | MS2 |
| FR-ADM-012 | The system shall record an audit entry (actor, target, action, time) for user creation, link regeneration, activation, disable, enable, role change, budget change and deletion. | Should | MS2 |
| FR-ADM-013 | The system shall let an Admin view the audit log. | Could | MS2 |
| FR-ADM-014 | The system shall let an Admin view each user's token usage by day. | Should | MS3 |

### 3.3 Threads and Recents (THR)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-THR-001 | The system shall create a thread when the user sends the first message of a new chat. | Must | MS2 |
| FR-THR-002 | The system shall list the user's threads in the sidebar under Recents, ordered by last activity (newest first), with cursor pagination of 50 per page. | Must | MS2 |
| FR-THR-003 | The system shall restore a thread's full history on open, including thinking, tool steps and compaction dividers. | Must | MS2 |
| FR-THR-004 | The system shall let a user rename a thread inline (1 to 120 characters). | Must | MS2 |
| FR-THR-005 | The system shall let a user delete a thread after confirmation, permanently removing its messages and summaries. | Must | MS2 |
| FR-THR-006 | The system shall generate a thread title with the small model after the first completed exchange. If that fails, it shall use the first 40 characters of the first message. A user rename shall override any generated title. | Should | MS3 |
| FR-THR-007 | The system shall support a direct link to a thread. Opening another user's thread shall return a not-found result. | Must | MS2 |
| FR-THR-008 | The system shall let a user search their threads by title. | Could | MS2 |

### 3.4 Conversation and Streaming (CHT)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-CHT-001 | The system shall let a user send a message of up to 8,000 characters. Enter shall send and Shift+Enter shall insert a new line. | Must | MS1 |
| FR-CHT-002 | The system shall stream each assistant response incrementally over a single event stream per turn. | Must | MS1 |
| FR-CHT-003 | The event stream shall use these event types: `run_started`, `thinking_delta`, `tool_start`, `tool_end`, `text_delta`, `title`, `compacted`, `usage`, `done`, `error`. | Must | MS1 |
| FR-CHT-004 | The system shall let the user stop a running response. Stopping shall cancel the run and keep the partial answer with status `stopped`. | Must | MS1 |
| FR-CHT-005 | The system shall let the user regenerate the last assistant response. | Should | MS3 |
| FR-CHT-006 | The system shall let the user edit their last message and resend it, discarding the messages after it. | Should | MS3 |
| FR-CHT-007 | The system shall let the user copy a message and copy any code block. | Must | MS1 |
| FR-CHT-008 | The system shall render Markdown (headings, lists, tables, links, code with syntax highlighting) from sanitized content. | Must | MS1 |
| FR-CHT-009 | The system shall allow only one active run per thread and shall reject a concurrent send with a clear message. | Must | MS1 |
| FR-CHT-010 | The system shall accept a client-generated message ID so that a retried send never creates a duplicate. | Must | MS1 |
| FR-CHT-011 | The system shall save the assistant message incrementally with a status of `streaming`, `complete`, `stopped` or `error`. | Must | MS1 |
| FR-CHT-012 | The system shall auto-scroll to new content unless the user scrolls up, and shall then offer a Jump to latest control. | Must | MS1 |
| FR-CHT-013 | The system shall show failures inline with a Retry action, distinguishing model error, rate limit, budget exceeded and network failure. | Must | MS1 |
| FR-CHT-014 | When the connection drops during a run, the system shall cancel the run, keep the partial text with status `error`, and show an interrupted state. | Must | MS1 |

### 3.5 Thinking and Agent Activity (THK)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-THK-001 | The system shall show a collapsible Thinking panel for each assistant turn that streams the provider-supplied reasoning summary as it arrives. | Must | MS3 |
| FR-THK-002 | The system shall show each tool step as a chip with a human-readable label, a status (running, done, failed) and its duration. | Must | MS3 |
| FR-THK-003 | The Thinking panel shall collapse automatically when answer text begins, show "Thought for N s", and be expandable. | Must | MS3 |
| FR-THK-004 | The system shall persist thinking content and tool steps with the message and replay them when the thread is reopened. | Must | MS3 |
| FR-THK-005 | The system shall not request, store or display raw chain-of-thought. | Must | MS3 |
| FR-THK-006 | When the model provides no reasoning summary, the system shall show tool steps and a generic "Working" status instead. | Must | MS3 |
| FR-THK-007 | The system shall let a user expand a tool step to see a brief input and result summary. | Could | MS3 |

### 3.6 Agent Loop and Tools (AGT)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-AGT-001 | The agent shall loop between model calls and tool calls until it produces a final answer or reaches a limit. | Must | MS3 |
| FR-AGT-002 | The system shall limit tool rounds to 8 per turn. On reaching the limit it shall give a best-effort answer with a notice. | Must | MS3 |
| FR-AGT-003 | The system shall enforce a 20-second timeout per tool call and report a failure to the model as a tool error rather than failing the run. | Must | MS3 |
| FR-AGT-004 | The v1 tools shall be `current_time` and `calculator`. No tool shall access the network. | Must | MS3 |
| FR-AGT-005 | The system shall build the system prompt from a versioned file with the current date, the user's display name and the thread summary, and shall record the prompt version on each assistant message. | Must | MS3 |
| FR-AGT-006 | The system shall read model names, context windows, output limits and prices from configuration, with a `main` and a `small` role. | Must | MS1 |
| FR-AGT-007 | The system shall choose the model provider and model by configuration (`LLM_PROVIDER`), through LangChain chat models. v1 shall support `openai`, `anthropic`, `ollama` and `fake`, and any other provider with a LangChain integration shall be addable by installing its package, adding a configuration entry and adding one case to the single model-access module (owner decision 2026-10-26, feature 002). Each provider entry shall define the model names for the `main` and `small` roles, API key variable, optional base URL, context window, output limit, prices, and whether it returns reasoning. Changing provider shall need no code change. | Must | MS1 |
| FR-AGT-008 | The system shall allow independent tool calls from one model response to run in parallel. | Could | MS3 |
| FR-AGT-009 | The `fake` provider shall stream scripted thinking, tool calls and text with no external calls, so the application and its tests run with no model, no key and no cost. Side tasks (title, compaction summary) shall use structured output on every provider that supports it. | Must | MS1 |

### 3.7 Short-Term Memory and Compaction (CMP)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-CMP-001 | For each turn the system shall build the model context from the system prompt, the thread summary (if any) and recent messages. | Must | MS4 |
| FR-CMP-002 | The system shall track prompt token usage per thread from provider usage data, with an estimator for the next call. | Must | MS4 |
| FR-CMP-003 | The system shall compact automatically before a model call when the estimated prompt reaches 75% of the model's context window. | Must | MS4 |
| FR-CMP-004 | Compaction shall first clear old tool outputs, then summarize older messages, keeping the most recent 6 turns verbatim. | Must | MS4 |
| FR-CMP-005 | The summary shall preserve decisions, facts, open tasks, user preferences and identifiers, and shall be stored with the range of messages it covers. | Must | MS4 |
| FR-CMP-006 | The user shall be able to trigger compaction with `/compact` (with optional focus text) or a button. | Should | MS4 |
| FR-CMP-007 | The full history shall remain stored and visible. The UI shall show a divider "Earlier messages were summarized" and the system shall emit a `compacted` event. | Must | MS4 |
| FR-CMP-008 | If compaction fails, the system shall fall back to dropping the oldest tool outputs and messages and shall show a notice, without failing the turn. | Must | MS4 |
| FR-CMP-009 | If the context still exceeds the model limit after compaction, the system shall show a plain-language message suggesting a new chat. | Must | MS4 |

### 3.8 Usage and Cost Control (USG)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-USG-001 | The system shall record each model call (user, thread, message, model, kind, input and output tokens, estimated cost), where kind is chat, compact or title. | Must | MS3 |
| FR-USG-002 | The system shall enforce a per-user daily token budget before starting a run and show a clear message when it is exceeded. | Must | MS3 |
| FR-USG-003 | The system shall let a user see their usage for today. | Should | MS3 |
| FR-USG-004 | The system shall cap the output tokens of each model call by configuration. | Must | MS3 |
| FR-USG-005 | The system shall limit each user to 10 messages per minute. | Must | MS3 |
| FR-USG-006 | The system shall let an Admin set a global daily token cap that stops new runs when reached. | Should | MS3 |

### 3.9 User Interface (UIX)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| FR-UIX-001 | The application shall be a single-page application with a persistent shell: a 260 px collapsible sidebar, a sticky header and a routed main area. | Must | MS1 |
| FR-UIX-002 | The sidebar navigation shall be generated from one configuration list so that adding a tab requires no layout change. In v1 it shall contain New chat and (Admins only) Users. | Must | MS2 |
| FR-UIX-003 | The sidebar shall show Recents below the navigation and a user menu at the bottom with name, role, usage and Log out. | Must | MS2 |
| FR-UIX-004 | The application shall provide routes for login, invite acceptance, new chat, a thread and Admin Users, with route guards and a not-found page. | Must | MS2 |
| FR-UIX-005 | Below 820 px width the sidebar shall become a slide-in drawer. | Must | MS1 |
| FR-UIX-006 | The visual design shall follow the design tokens in the design system document (docs/ui/design-system.md), kept in a single shared CSS file. | Must | MS1 |
| FR-UIX-007 | Every list and page shall have loading, empty and error states. | Must | MS2 |
| FR-UIX-008 | Colors and spacing shall be defined as tokens so that a dark theme can be added later without restructuring. | Should | MS1 |

---

## 4. Non-Functional Requirements

### 4.1 Security (SEC)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-SEC-001 | Passwords shall be hashed with Argon2id and a per-user salt and shall never be logged or returned. | Must | MS2 |
| NFR-SEC-002 | Passwords shall be at least 12 characters and shall be rejected if on a common-password list. | Must | MS2 |
| NFR-SEC-003 | The access token shall last 15 minutes and the refresh token 7 days. Both shall be in HttpOnly, Secure (when not on localhost), SameSite=Lax cookies. The refresh token shall rotate on use, be stored hashed, and be revoked on logout, disable and password reset. | Must | MS2 |
| NFR-SEC-004 | State-changing requests shall be protected against CSRF using SameSite cookies plus a required custom header. | Must | MS2 |
| NFR-SEC-005 | CORS shall allow only the configured application origin with credentials. | Must | MS1 |
| NFR-SEC-006 | After 5 failed logins for an identifier and client address within 15 minutes, further attempts shall be delayed or blocked for 15 minutes, with a generic response. | Must | MS2 |
| NFR-SEC-007 | Invite tokens shall be random with at least 128 bits of entropy, stored hashed, single-use and time-limited. | Must | MS2 |
| NFR-SEC-008 | Every data access shall be scoped to the authenticated user in the data-access layer. Access to another user's resource shall return not-found. Automated tests shall cover this for every resource type. | Must | MS2 |
| NFR-SEC-009 | Every admin endpoint shall check the Admin role on the server. | Must | MS2 |
| NFR-SEC-010 | Rendered content shall be sanitized, raw HTML shall not be rendered, and external links shall use `rel="noopener noreferrer"`. | Must | MS1 |
| NFR-SEC-011 | Input limits shall apply: message 8,000 characters, request body 256 KB. | Must | MS1 |
| NFR-SEC-012 | Secrets shall come from environment variables only. `.env` shall be git-ignored and never committed (no committed template; constitution v1.1.0), and model provider API keys shall never reach the browser or logs. | Must | MS1 |
| NFR-SEC-013 | Tool results shall be treated as data, not instructions, and v1 tools shall have no network access. | Must | MS3 |
| NFR-SEC-014 | The backend shall send security headers: Content-Security-Policy, X-Content-Type-Options, frame-ancestors none, and Referrer-Policy. | Should | MS1 |
| NFR-SEC-015 | Dependency vulnerability scanning shall run in CI. | Should | MS1 |

### 4.2 Privacy and Data (PRV)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-PRV-001 | Messages and summaries shall be readable only by their owner. | Must | MS2 |
| NFR-PRV-002 | Logs at normal levels shall not contain message text, passwords or tokens. | Must | MS1 |
| NFR-PRV-003 | Deleting a thread or user shall permanently remove the related rows in the same transaction, with no soft-delete. | Must | MS2 |
| NFR-PRV-004 | The application shall tell users that their messages are processed by an external model provider. | Should | MS2 |
| NFR-PRV-005 | Third-party tracing (such as LangSmith) shall be off by default and enabled only in a development environment with synthetic data. | Must | MS1 |

### 4.3 Performance (PRF)

Targets apply at the load in ASM-002 on a developer-class machine, excluding model latency.

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-PRF-001 | `run_started` shall reach the browser within 500 ms (p95) of the request. | Must | MS1 |
| NFR-PRF-002 | The backend shall add no more than 150 ms (p95) between receiving a model token and emitting the matching event. | Must | MS1 |
| NFR-PRF-003 | The first Recents page shall load within 800 ms (p95) for a user with 1,000 threads. | Should | MS2 |
| NFR-PRF-004 | Opening a 200-message thread shall render within 1.5 s. | Should | MS2 |
| NFR-PRF-005 | The interface shall not block for more than 100 ms during streaming, and Markdown re-rendering shall be throttled to at most once per animation frame. | Must | MS1 |
| NFR-PRF-006 | Compaction shall not block the interface, and shall complete within 15 s typically. | Should | MS4 |
| NFR-PRF-007 | The initial JavaScript bundle shall not exceed 500 KB gzipped. | Should | MS1 |

### 4.4 Reliability (REL)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-REL-001 | A backend restart shall not lose any persisted message. Interrupted runs shall be marked and keep their partial text. | Must | MS1 |
| NFR-REL-002 | Database migrations shall be versioned and repeatable. | Must | MS1 |
| NFR-REL-003 | Failures in title generation or compaction shall degrade gracefully and never fail the user's turn. | Must | MS3 |
| NFR-REL-004 | Every outbound call shall have a timeout. A run shall have an overall limit of 120 seconds, and transient provider errors shall be retried at most twice with backoff. | Must | MS1 |
| NFR-REL-005 | The backend shall expose `/healthz` and `/readyz` endpoints. | Must | MS1 |
| NFR-REL-006 | Foreign keys and cascade rules shall maintain referential integrity. | Must | MS1 |
| NFR-REL-007 | A documented backup and restore procedure shall exist for the database. | Could | MS4 |

### 4.5 Usability (USA)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-USA-001 | The interface shall show the user's message and a working indicator within 200 ms of sending. | Must | MS1 |
| NFR-USA-002 | Error messages shall use plain language and shall not expose technical or backend detail. | Must | MS1 |
| NFR-USA-003 | An unsent draft shall survive navigation and page refresh. | Should | MS1 |

### 4.6 Accessibility (ACC)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-ACC-001 | The application shall meet WCAG 2.1 AA, including text contrast of at least 4.5:1. | Must | All |
| NFR-ACC-002 | Every function shall be operable by keyboard with a visible focus indicator. | Must | All |
| NFR-ACC-003 | New assistant text shall be announced through a polite live region, throttled to avoid flooding. | Should | MS1 |
| NFR-ACC-004 | Dialogs shall trap focus and place initial focus on the safe action. | Must | MS2 |
| NFR-ACC-005 | Animations shall respect the reduced-motion setting. | Should | MS1 |

### 4.7 Compatibility (COM)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-COM-001 | The application shall work in the latest two versions of Chrome, Edge, Firefox and Safari. | Must | MS1 |
| NFR-COM-002 | The layout shall work from 360 px width upward. | Must | MS1 |

### 4.8 Maintainability (MNT)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-MNT-001 | Every functional requirement shall map to at least one automated test or a documented manual check. | Must | All |
| NFR-MNT-002 | The backend shall keep API, domain and persistence layers separate, with the model provider behind an interface. | Must | MS1 |
| NFR-MNT-003 | Angular components shall contain no business logic beyond presentation and calling services. | Must | MS1 |
| NFR-MNT-004 | Linting and type checks shall run in CI for both projects. | Should | MS1 |
| NFR-MNT-005 | Significant design choices shall be recorded in the architecture document (docs/architecture.md). | Should | All |
| NFR-MNT-006 | Code and architecture shall be as simple as possible: no layer, pattern or abstraction without a present need, small functions, clear names, early returns, and type hints (Python) or strict types (TypeScript) everywhere. A plan that adds structure shall justify it. | Must | All |
| NFR-MNT-007 | Modern language features that shorten code without hiding intent shall be preferred (for example comprehensions, dataclasses or Pydantic models, `match`, f-strings, async/await, Angular signals and built-in control flow). Clever one-liners, metaprogramming and deep nesting shall not be used. The code shall stay readable to a developer with a C# background. | Must | All |
| NFR-MNT-009 | Every change that adds, removes or changes an API route (path, method, request, response, error code or event) shall update the Postman collection in `postman/` in the same feature, including the description, saved examples and tests. A feature is not done until the collection matches the code. The collection and its environment shall contain no secrets. | Must | All |

### 4.9 Logging and Observability (OBS)

Logging serves two purposes: diagnosing problems, and auditing security-relevant events. Conversation content is recorded only when the log level is DEBUG (NFR-OBS-005).

**Backend**

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-OBS-001 | The backend shall write structured JSON logs, one object per line, with timestamp (UTC), level, logger name, message, environment and application version, plus request ID, user ID, thread ID and run ID wherever they apply. | Must | MS1 |
| NFR-OBS-002 | The log level shall be set by one configuration value (`LOG_LEVEL`, default INFO). Convention: DEBUG for full detail including content, INFO for normal events, WARNING for recoverable problems, ERROR for failed operations. A separate `APP_ENV` setting (`development` or `production`, default `production`) applies: with `APP_ENV=production` the backend shall refuse to start when `LOG_LEVEL=DEBUG`; with `development` it starts and logs a warning. | Must | MS1 |
| NFR-OBS-003 | The backend shall log the following event categories: (a) every request with method, route, status and duration; (b) authentication events (login success and failure, logout, lockout, session refresh failure, invite use); (c) administrator actions; (d) agent runs (start, each model call with model, token counts and latency, each tool call with name, duration and status, end with final status); (e) compaction (trigger, tokens before and after, outcome); (f) title generation failures. | Must | MS1 |
| NFR-OBS-004 | The backend shall accept an `X-Request-ID` header, generate one if absent, return it on every response, and include it in all log lines and in every error response body, so a user-visible error can be traced to its log lines. | Must | MS1 |
| NFR-OBS-005 | At INFO level and above, logs shall not contain message text, prompts, model output or thread titles, and shall carry lengths and token counts instead. At DEBUG level they shall also record that content, prompts, tool inputs and results, and full request and response detail. At every level a redaction filter shall mask passwords, tokens, cookies, invite links and API keys. DEBUG shall be used only for development, and the application shall log a startup warning when it is on. This supports NFR-PRV-002. | Must | MS1 |
| NFR-OBS-006 | The backend shall write logs to standard output. In development it shall also write a rotating file (10 MB per file, 5 files). The retention period shall be configurable (default 14 days). | Must | MS1 |
| NFR-OBS-007 | Unhandled exceptions shall be logged with a stack trace and request ID. The user shall see only a generic message plus the request ID. | Must | MS1 |
| NFR-OBS-008 | Run duration, tool-call count and error rate per run shall be recorded. | Should | MS3 |
| NFR-OBS-009 | The usage table shall allow cost to be reported by user, day and kind. | Must | MS3 |
| NFR-OBS-010 | Security events (NFR-OBS-003 b and c) shall be logged on a dedicated `security` logger so they can be filtered or routed separately. | Should | MS1 |

**Frontend**

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-OBS-011 | The frontend shall provide one `LoggerService` with levels (debug, info, warn, error) and a configurable minimum level. Direct `console.*` calls shall be forbidden by a lint rule. Console output shall be enabled in development and limited to warn and above in production. | Must | MS1 |
| NFR-OBS-012 | The frontend shall capture unhandled errors (Angular error handler, `window.onerror` and unhandled promise rejections) and route them through the `LoggerService`. | Must | MS1 |
| NFR-OBS-013 | An HTTP interceptor shall add `X-Request-ID` to every API request and log failed requests (status, path without query string, duration, request ID) and requests slower than 3 seconds. | Must | MS1 |
| NFR-OBS-014 | The frontend shall log the stream lifecycle for each run: connection opened, time to first event, time to first text, event counts by type, normal end, abort, and error. Content shall not be logged. | Must | MS1 |
| NFR-OBS-015 | The frontend shall ship warn and error entries to the backend through `POST /api/v1/client-logs`, batched (at most every 10 seconds or 20 entries) and flushed on page unload. Shipping failures shall be dropped silently and shall never break the UI or loop. | Must | MS1 |
| NFR-OBS-016 | Each client log entry shall contain timestamp, level, message, route name, application version, a per-tab session ID, the request ID where known, and the browser name and version. It shall not contain message text, tokens, form values or URL query strings. | Must | MS1 |
| NFR-OBS-017 | The client-log endpoint shall require authentication (a limited anonymous allowance applies to the login page), validate a strict schema, accept at most 16 KB per request and 20 requests per minute per user, and truncate long messages. The backend shall write accepted entries to the log stream tagged `source=frontend` with the user ID and the client's request ID. | Must | MS1 |
| NFR-OBS-018 | The frontend shall record sampled performance entries at INFO level (time to first token, run duration, thread load time) to support NFR-PRF targets. | Could | MS1 |
| NFR-OBS-019 | When an error is shown to the user, the interface shall display the request ID (for example "Reference: 8f3a…") so it can be quoted when reporting a problem. | Should | MS1 |

### 4.10 Testability and Deployability (TST)

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-TST-001 | Automated tests shall run with the `fake` provider by default, offline and free. A small set of smoke tests may run against the `ollama` provider (free) or a hosted provider, using strict output limits, temperature 0 and structured output, and shall assert on structure, not exact wording. Logic that needs no model shall be tested without one. | Must | MS1 |
| NFR-TST-002 | The stream event contract shall be covered by automated tests. | Must | MS1 |
| NFR-TST-003 | An end-to-end smoke test shall cover login, send, streaming and stop. | Should | MS1 |
| NFR-TST-004 | A single command shall start the entire stack locally. | Must | MS1 |

### 4.11 Deployment (DEP)

The design is in [architecture.md](architecture.md), section "Deployment". A reverse proxy such as nginx is deliberately not part of v1 and may be added later without application changes.

| ID | Requirement | Priority | Milestone |
|----|-------------|----------|-----------|
| NFR-DEP-001 | The system shall run as two containers (database and application) defined in one `docker-compose.yml`, started with `docker compose up --build`. | Must | MS1 |
| NFR-DEP-002 | Only the application container shall publish a port to the host (default 8090). The database shall be reachable only on the private Compose network and on the loopback address of the host (`127.0.0.1:5434`, for local tools); never from other computers. | Must | MS1 |
| NFR-DEP-003 | The application container shall serve the built single-page application and the API from the same origin, with API routes taking priority over the single-page-app fallback. | Must | MS1 |
| NFR-DEP-004 | Streamed responses shall be sent unbuffered, with headers that stop intermediaries from buffering them, so a proxy can be added later without changing the application. | Must | MS1 |
| NFR-DEP-005 | Services shall start in dependency order using health checks (database, then application). | Must | MS1 |
| NFR-DEP-006 | The backend container shall apply pending database migrations on start, repeatably and without data loss. | Must | MS1 |
| NFR-DEP-007 | Database data shall persist in a named volume across restarts and rebuilds. | Must | MS1 |
| NFR-DEP-008 | All configuration shall come from environment variables, kept locally in `.env`. Every key shall be documented in the features' `contracts/configuration.md`. Startup shall fail with a clear message when a required value is missing. | Must | MS1 |
| NFR-DEP-009 | Backend and frontend images shall build without secrets and shall not contain `.env` or API keys. Backend containers shall run as a non-root user. | Must | MS1 |
| NFR-DEP-010 | The provider configuration keys shall be documented with a working default, and the application shall start and report a clear message if the selected provider cannot be reached or its key is missing. | Must | MS1 |
| NFR-DEP-011 | A development override shall provide hot reload for both applications and shall publish extra ports on loopback only. | Should | MS1 |
| NFR-DEP-012 | Container logs shall be rotated (10 MB x 5 files per service) and a documented command shall create the first administrator. | Must | MS1 |

---

## 5. Business Rules

Shared rules that apply across features. Each has a stable ID and is referenced by specs and tests.

| ID | Rule | Enforced by (examples) |
|----|------|------------------------|
| BR-001 | The system is closed: only users created by an Admin exist. There is no self-registration. | FR-ADM-001, FR-ADM-002 |
| BR-002 | Each user has exactly one role: Admin or User. | FR-ADM-002, FR-ADM-008 |
| BR-003 | Admins manage accounts and budgets but cannot read any user's threads or messages. | NFR-SEC-008, NFR-PRV-001 |
| BR-004 | The daily token budget is checked before a run starts. | FR-USG-002 |
| BR-005 | A thread has at most one active run at a time. | FR-CHT-009 |
| BR-006 | Application tables are the source of truth for conversation state. The agent graph is rebuilt from them on every turn. No checkpointer is used in v1. | architecture.md |
| BR-007 | The interface shows the full history. The model receives the compacted context. | FR-CMP-001, FR-CMP-007 |
| BR-008 | An invite link is shown exactly once, at creation or regeneration, and can never be retrieved again. Only its hash is stored. | FR-ADM-003, NFR-SEC-007 |

Adding a rule: give it the next free ID, state it in one sentence, and name the requirement that enforces it.

----|------|
| BR-001 | The system is closed: only Admin-created users exist. |
| BR-002 | Each user has exactly one role: Admin or User. |
| BR-003 | Admins manage accounts and budgets but cannot read any user's threads or messages. |
| BR-004 | The daily token budget is checked before a run starts. |
| BR-005 | A thread has at most one active run. |
| BR-006 | Application tables are the source of truth for conversation state. |
| BR-007 | The UI shows full history, while the model receives the compacted context. |
| BR-008 | An invite link is disclosed exactly once, at creation or regeneration, and is never retrievable afterwards. |

---

## 6. Constraints

| ID | Constraint |
|----|-----------|
| CON-001 | Angular single-page application with plain CSS tokens and no UI framework. |
| CON-002 | Python 3.12 backend using FastAPI and LangGraph. |
| CON-003 | PostgreSQL for all application data. |
| CON-004 | Model inference through a configurable provider (OpenAI, Anthropic Claude, Ollama, others) using keys supplied by the owner. |
| CON-005 | Docker Compose for local deployment (NFR-DEP-001 to 012). |

---

## 7. Interfaces

### 7.1 Stream Events

| Event | Payload summary |
|-------|-----------------|
| `run_started` | Run ID, thread ID, message ID |
| `thinking_delta` | Text fragment of the reasoning summary |
| `tool_start` | Tool step ID, label |
| `tool_end` | Tool step ID, status, duration, brief result summary |
| `text_delta` | Text fragment of the answer |
| `title` | Generated thread title |
| `compacted` | Number of messages summarized |
| `usage` | Input and output tokens for the run |
| `done` | Final status |
| `error` | Error category and user-safe message |

### 7.2 REST Resources

| Area | Operations |
|------|-----------|
| Auth | login, refresh, logout, change password, accept invite |
| Admin users | create, list, update, disable, enable, delete, regenerate invite, audit log, usage |
| Threads | list, get with messages, rename, delete |
| Runs | send message (streamed), stop, regenerate, edit last message, compact |
| Usage | today's usage |
| Client logs | `POST /api/v1/client-logs` (batched warn and error entries) |
| Operations | `/healthz`, `/readyz` |

### 7.3 External

| Interface | Notes |
|-----------|-------|
| Model provider (OpenAI, Anthropic Claude, Ollama or another) | Chat, tool calls, structured output and streamed reasoning where offered. Availability of reasoning summaries differs by provider and model and is unverified (ASM-001). |
| PostgreSQL | Single database for application data. |

---

## 8. Requirements Traceability (Summary)

Phase level. Small milestones are in [roadmap.md](roadmap.md).

| Phase | Requirements delivered |
|-------|------------------------|
| MS1 | FR-AGT-006, 007, 009; FR-CHT-001 to 004, 007 to 014; FR-UIX-001, 005, 006, 008; NFR-ACC-003, 005; NFR-COM-001, 002; NFR-DEP-001 to 012; NFR-MNT-002 to 004; NFR-OBS-001 to 007, 010 to 019; NFR-PRF-001, 002, 005, 007; NFR-PRV-002, 005; NFR-REL-001, 002, 004 to 006; NFR-SEC-005, 010 to 012, 014, 015; NFR-TST-001 to 004; NFR-USA-001 to 003 |
| MS2 | FR-ADM-001 to 013; FR-AUT-001 to 007; FR-THR-001 to 005, 007, 008; FR-UIX-002 to 004, 007; NFR-ACC-004; NFR-PRF-003, 004; NFR-PRV-001, 003, 004; NFR-SEC-001 to 004, 006 to 009 |
| MS3 | FR-ADM-014; FR-AGT-001 to 005, 008; FR-CHT-005, 006; FR-THK-001 to 007; FR-THR-006; FR-USG-001 to 006; NFR-OBS-008, 009; NFR-REL-003; NFR-SEC-013 |
| MS4 | FR-CMP-001 to 009; NFR-PRF-006; NFR-REL-007 |
| All | NFR-ACC-001, 002; NFR-MNT-001, 005 to 007, 009. These apply to every milestone and are checked in each one. |

MS1 by small milestone:

| Milestone | Requirements |
|-----------|--------------|
| BE-01 | NFR-DEP-008; NFR-REL-005; NFR-MNT-002; NFR-SEC-005, 012, 014 |
| BE-02 | NFR-OBS-001 to 007, 010; NFR-PRV-002 |
| BE-03 | NFR-DEP-001, 005 to 007; NFR-REL-002, 006 |
| BE-04 | FR-AGT-006, 007, 009; NFR-PRV-005 |
| BE-05 | FR-CHT-001 to 003, 013; NFR-DEP-004; NFR-TST-002; NFR-SEC-011; NFR-PRF-001, 002; NFR-REL-004 |
| BE-06 | FR-CHT-010, 011 |
| BE-07 | FR-CHT-004, 009, 014; NFR-REL-001 |
| BE-08 | NFR-OBS-015 (server side), 016, 017 |
| BE-09 | FR-AGT-007; ASM-001 |
| FE-01 | FR-UIX-006, 008; NFR-OBS-011; NFR-MNT-003, 004; NFR-PRF-007; NFR-ACC-005 |
| FE-02 | FR-UIX-001, 005; NFR-COM-002; NFR-COM-001 |
| FE-03 | FR-CHT-001, 007, 008, 012; NFR-SEC-010; NFR-ACC-003; NFR-USA-003 |
| FE-04 | FR-CHT-002, 003; NFR-PRF-005; NFR-OBS-014 |
| FE-05 | FR-CHT-004, 010, 013, 014; NFR-USA-001; NFR-USA-002 |
| FE-06 | NFR-OBS-012, 013, 015, 016, 019; NFR-OBS-018 |
| X-01 | NFR-DEP-001 to 003, 009, 012; NFR-TST-004; NFR-DEP-010, 011 |
| X-02 | NFR-TST-001, 003; NFR-SEC-015 |


---

## 9. Acceptance Criteria Summary

- **MS1:** A user sends a message and sees a streamed answer, can stop it, and the partial text is kept. Sending twice quickly to one thread is rejected. A duplicate retry creates one message. Backend and frontend logs for the run share one request ID, contain no message text at INFO level or above, and a deliberately thrown frontend error appears in the backend log tagged `source=frontend`.
- **MS2:** An Admin creates a user and receives a one-time link. The user sets a password, logs in and sees only their own threads. A disabled user is signed out. Another user's thread URL returns not-found. An Admin cannot open any user's chats.
- **MS3:** A question needing the calculator shows a tool chip and a Thinking panel that collapses when the answer starts. Reopening the thread replays both. A user over budget gets a clear message and no model call is made. A runaway loop stops at 8 rounds.
- **MS4:** A long thread compacts automatically at the threshold with a visible divider. `/compact` works. The UI still shows every message. A forced compaction failure does not fail the turn.

---

## 10. Out of Scope for v1

Long-term (cross-chat) memory, including memory tools, extraction and a Memory page. Only short-term memory within a thread (history plus compaction) is in v1. File and image upload, voice input and output, image generation, sharing links, canvas or artifacts, web search or any network tool, tables, charts or SQL answers (planned later), multi-tenant organizations, single sign-on, email sending, native mobile apps, a model picker, dark theme, and languages other than English.

---

## 11. Risks

| Risk | Mitigation |
|------|-----------|
| Reasoning summaries may not be available for the key | Show tool steps and a "Working" status (FR-THK-006), verify early (ASM-001) |
| Credit exhaustion | Loop limits, budgets, small model for side tasks, free local or fake provider for development and tests (FR-USG, FR-AGT, NFR-TST-001) |
| Streaming complexity (disconnects, duplicates) | Single-run rule, idempotent sends, incremental saves (FR-CHT-009 to 011, 014) |

---

## 12. Open Items

Accepted on 2026-10-21 and now part of the requirements: admins cannot read other users' content (BR-003), and users are onboarded by a one-time invite link (FR-ADM-003).

| ID | Proposed decision | Status |
|----|-------------------|--------|
| P-1 | "ID" means the credential identifier (username-style) with an optional email. | Proposed |
| P-4 | Main model name and reasoning-summary availability (ASM-001). | Open |
| P-5 | Default limits (75% compaction threshold, 8 tool rounds, 10 messages per minute, 72-hour invites) are starting values to tune. | Proposed |
