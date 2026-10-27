<!--
Sync Impact Report
- Version: 1.1.0 -> 1.2.0 (MINOR: one principle added)
- Added: X. Documented API Routes. It writes down the route-docstring rule that features 001 and 002 already
  followed as an owner instruction (002 spec FR-027, "Principle X ... pending"), and adds the owner's new rule that
  the Postman collection in postman/ is kept in step with every route change.
- Changed principles: none. Removed: none.
- Requirements: SRS NFR-MNT-009 added (Postman collection), and listed under "All" in the milestone traceability.
- Templates: .specify/templates/tasks-template.md (Polish task "Postman collection updated"), plan-template.md
  (Constitution Check reminder). spec-template.md and checklist-template.md need no change.
- Runtime guidance: CLAUDE.md, .claude/skills/project-context/SKILL.md, README.md, docs/roadmap.md updated.
- Follow-up: none.
-->
# Agentic Chat Assistant Constitution

## Core Principles

### I. Spec First
No code is written without an approved spec, plan and tasks for the feature. Every spec and task
MUST cite the requirement IDs it delivers (FR-, NFR-, BR-). Requirements MUST NOT be invented. If
code and a spec disagree, work stops and the owner is asked.
*Rationale:* the documents are the source of truth, and traceability shows that each requirement is
built and tested. (NFR-MNT-001)

### II. Configurable, Cheap Model Use
The model provider and model MUST be chosen by configuration (`LLM_PROVIDER`: `openai`,
`anthropic`, `ollama` or `fake`) through LangChain chat models. Application code outside the single
model-access module MUST NOT contain provider-specific code. Automated tests MUST use the `fake`
provider by default and MUST NOT spend credits or need a key. A few smoke tests MAY use Ollama or a
hosted model, with strict output limits, temperature 0 and structured output, and MUST assert on
structure, not exact wording. Logic that needs no model (budgets, limits, access control, compaction
rules) MUST be tested without one.
*Rationale:* any model can be swapped in without code changes, and tests stay free and repeatable.
(FR-AGT-007, FR-AGT-009, NFR-TST-001)

### III. Logging by Level
At INFO and above, logs MUST NOT contain message text, prompts, model output or thread titles.
`LOG_LEVEL=DEBUG` logs everything including content, is for development only, and MUST trigger a
startup warning. At every level, passwords, tokens, cookies, invite links and API keys MUST be
masked.
*Rationale:* normal logs stay private, debugging still gets full detail, and credentials never
leak. (NFR-OBS-002, NFR-OBS-005)

### IV. User Isolation and Role Checks
Every data query MUST be scoped to the logged-in user, and another user's resource MUST return
not-found. Every admin route MUST check the Admin role on the server. Both rules MUST be covered by
automated tests for every resource type and admin route.
*Rationale:* conversations are private, including from Admins. (NFR-SEC-008, NFR-SEC-009, BR-003)

### V. No Secrets in Code, Images or Git
Configuration MUST come from environment variables only, kept locally in `.env`, which is git-ignored and
never committed. There is no committed template; every key, its default and its rule are documented in the
features' `contracts/configuration.md`. Images MUST build without secrets, and API keys MUST never reach the browser.
*Rationale:* a leaked key costs money and trust; one local `.env` avoids keeping a second copy of the keys in step.
(NFR-SEC-012, NFR-DEP-008, NFR-DEP-009)

### VI. Single Source of Truth
Conversation state MUST live in our own PostgreSQL tables. The agent graph is rebuilt from them on
every turn, and no LangGraph checkpointer is used. Documents state each fact once and link to it.
*Rationale:* one copy of the state keeps the UI, the model, compaction and deletion consistent.
(BR-006)

### VII. Simple Front End
The front end uses Angular standalone components with signals and plain CSS tokens from
`docs/ui/design-system.md`. No UI framework is allowed; `@angular/cdk` MAY be used for behavior.
Components MUST hold presentation only and call services for everything else.
*Rationale:* the design stays easy to restyle, and logic stays testable outside components.
(NFR-MNT-003)

### VIII. Small, Reviewable Changes
Work covers one feature at a time, split into small tasks. Each change ships with its tests.
`docs/status.md` MUST be updated before a session ends.
*Rationale:* the owner reviews everything, and small steps keep the review effective.
(NFR-MNT-001, NFR-MNT-005)

### IX. Simple and Readable Above All
Code and architecture MUST be as simple as possible and readable by a developer with a C#
background. A layer, pattern, abstraction or dependency MUST NOT be added unless the current feature
needs it. Prefer modern features that shorten code and keep it clear: comprehensions, dataclasses or
Pydantic models, `match`, f-strings, async/await, Angular signals and built-in control flow. Do not
use clever one-liners, metaprogramming or deep nesting. Write small functions with clear names, early
returns and full type hints (Python) or strict types (TypeScript). A plan that adds structure MUST
justify it.
*Rationale:* the owner reads and maintains everything the agent writes. (NFR-MNT-006, NFR-MNT-007)

### X. Documented API Routes
Every route handler MUST have a docstring with the requirement IDs it delivers, a numbered Workflow,
every Returns status, a sample request, and sample responses for success and error. For a streaming
route the sample success response MUST show the event lines.
Every change that adds, removes or changes an API route (path, method, request, response, error code
or event) MUST update the Postman collection in `postman/` in the same feature, including the
description, saved examples and tests. A feature is not done until the collection matches the code.
The collection and its environment MUST NOT contain passwords, API keys or tokens.
*Rationale:* the owner can read what a route does in the code, and try every route at once in
Postman, with examples that match the code. (NFR-MNT-009)

## Technology

- Front end: Angular single-page app (CON-001).
- Back end: Python 3.12, FastAPI with LangGraph (CON-002).
- Database: PostgreSQL for all application data (CON-003).
- Model: provider chosen by configuration through LangChain: `openai`, `anthropic`, `ollama` or
  `fake` (CON-004).
- Deployment: Docker Compose with two containers, `db` and `app`. The app serves the Angular build
  and the API from one origin. No nginx in v1 (NFR-DEP-001).

## Governance

- This constitution overrides every other practice document, including `CLAUDE.md`.
- It changes only by an explicit amendment approved by the owner. The amendment names
  the principles affected and the new version.
- Versioning is semantic. MAJOR: a principle is removed or redefined. MINOR: a principle or section
  is added or materially expanded. PATCH: wording or clarification only.
- Every plan MUST pass the Constitution Check in `plan-template.md`. Any violation MUST be justified
  in the plan's Complexity Tracking table, or the plan is changed.

**Version**: 1.2.0 | **Ratified**: 2026-10-21 | **Last Amended**: 2026-10-27

**Amendment 1.1.0 (2026-10-27, approved by the owner)**: Principle V no longer requires a committed `.env.example`;
configuration lives only in the local, git-ignored `.env`, and the keys are documented in `contracts/configuration.md`.
Affects Principle V and SRS NFR-SEC-012, NFR-DEP-008 and NFR-DEP-010.

**Amendment 1.2.0 (2026-10-27, approved by the owner)**: Principle X added. It records the route-docstring rule
already in use since feature 001, and requires the Postman collection in `postman/` to be updated with every route
change in the same feature. Affects Principle X (new) and SRS NFR-MNT-009 (new).
