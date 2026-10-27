# Roadmap

Parent: [product brief](product-brief.md). Requirements: [srs.md](srs.md).

## How this roadmap works

- **Phases (MS1 to MS4)** are the big themes. The requirements tables use these labels in their Milestone column.
- **Milestones** are small steps inside a phase. Each is one thing you can check in minutes. They are split by track:
  **BE** backend, **FE** frontend, **X** both together (integration).
- A milestone is done when its **check** passes, not when code exists.
- Backend and frontend tracks run in parallel where the dependency column allows. The frontend can build against the API
  contract in [architecture.md](architecture.md) before the backend endpoint exists.
- **Spec Kit features** group a few related milestones. Each feature's `tasks.md` is organised by milestone, so progress
  is still tracked milestone by milestone. Task completion lives only in `tasks.md`. This file holds milestone status.
- Plan only the current and next phase in detail. Later phases stay as short outlines.

Status values: not started, in progress, done.

---

## Phase MS1: Streaming chat, with the base in place

Goal: a person types a message and watches a streamed answer, can stop it, and problems are traceable in logs. One command starts it.

### Backend track

| ID | Milestone | Check (done when) | Requirements | Depends on | Status |
|----|-----------|-------------------|--------------|------------|--------|
| BE-01 | Backend base: FastAPI project, config from environment, health endpoints, test runner | `pytest` passes and `GET /healthz` returns OK locally | NFR-DEP-008, NFR-REL-005, NFR-MNT-002; NFR-SEC-005, 012, 014 | none | done |
| BE-02 | Logging and request IDs: JSON logs, `X-Request-ID`, level from `LOG_LEVEL`, masking | A response carries `X-Request-ID` and the same ID is in the log line. At DEBUG the log shows the request body, at INFO it does not, and a password is masked in both | NFR-OBS-001 to 007, NFR-OBS-010; NFR-PRV-002 | BE-01 | done |
| BE-03 | Database and Compose: PostgreSQL container, Alembic migrations, first tables (users with one development user, threads, messages) | `docker compose up` starts the database and the backend, the migration creates the three tables and the development user, and `/readyz` fails when the database is stopped | NFR-DEP-001, 005, 006, 007, NFR-REL-002, 006 | BE-01 | done |
| BE-04 | Model provider by configuration: `models.yaml`, provider chosen by `LLM_PROVIDER`, `fake` provider | A test streams scripted chunks with `fake`. Changing `LLM_PROVIDER` to `ollama` builds that model with no code change | FR-AGT-006, 007, 009; NFR-PRV-005 | BE-01 | done |
| BE-05 | Stream endpoint: `POST /chat/stream` returns events | `curl` shows `run_started`, `text_delta` events and `done`. A message over 8,000 characters is rejected. A model error arrives as an `error` event with a category | FR-CHT-001, 002, 003, 013, NFR-DEP-004, NFR-TST-002; NFR-SEC-011; NFR-PRF-001, 002; NFR-REL-004 | BE-02, BE-04 | done |
| BE-06 | Save messages: thread created on first message, the development user from BE-03 as owner, incremental saving, no duplicates | After a stream, the thread and both messages exist. Sending the same client message ID twice creates one message. The assistant message goes from `streaming` to `complete` | FR-CHT-010, 011 | BE-03, BE-05 | done |
| BE-07 | Stop and run rules: stop endpoint, one active run per thread, dropped connection | Stop ends the stream and keeps the partial text as `stopped`. A second send during a run is rejected. Closing the connection mid-run saves the partial text as `error` | FR-CHT-004, 009, 014; NFR-REL-001 | BE-06 | done |
| BE-08 | Client log endpoint: `POST /client-logs` | A valid batch appears in the logs tagged `source=frontend`. An oversized or too frequent request is rejected | NFR-OBS-015 (server side), 016, 017 | BE-02 | not started |
| BE-09 | Real model check: one answer through each provider you have | An answer streams through `ollama`, and through `openai` or `anthropic` if you have a key. Notes recorded on whether reasoning is returned (ASM-001) | FR-AGT-007, ASM-001 | BE-07 | not started |

### Frontend track

| ID | Milestone | Check (done when) | Requirements | Depends on | Status |
|----|-----------|-------------------|--------------|------------|--------|
| FE-01 | Angular base: project, strict types, design tokens in `styles.css`, `LoggerService`, lint rules | `ng serve` shows a page styled with the tokens. `ng lint` passes and a direct `console.log` is flagged | FR-UIX-006, 008, NFR-OBS-011, NFR-MNT-003, 004; NFR-PRF-007; NFR-ACC-005 | none | not started |
| FE-02 | App shell: sidebar, sticky header, routed main area, responsive drawer | The sidebar is 260 px, becomes a slide-in drawer below 820 px, and routes show placeholder pages | FR-UIX-001, 005, NFR-COM-002; NFR-COM-001 | FE-01 | not started |
| FE-03 | Chat page with sample data: message list, composer, Markdown, copy | Sample messages render Markdown and code with a copy button. Enter sends, Shift+Enter adds a line, and the limit is 8,000 characters. Auto-scroll works with "Jump to latest" | FR-CHT-001, 007, 008, 012; NFR-SEC-010; NFR-ACC-003; NFR-USA-003 | FE-02 | not started |
| FE-04 | Stream client: read the event stream and render it | With the backend running, an answer appears token by token and the page stays responsive | FR-CHT-002, 003, NFR-PRF-005, NFR-OBS-014 | FE-03, BE-05 | not started |
| FE-05 | Stop, errors and retry | Stop keeps the partial text. A failure shows an inline message with Retry and the right category. The send button is disabled while a run is active. The working indicator shows within 200 ms | FR-CHT-004, 010, 013, 014, NFR-USA-001; NFR-USA-002 | FE-04, BE-07 | not started |
| FE-06 | Frontend logging: global error capture, HTTP interceptor, shipping to the backend, reference ID on errors | A deliberately thrown error appears in the backend log tagged `source=frontend` with its request ID, and the error message shows the reference ID | NFR-OBS-012, 013, 015, 016, 019; NFR-OBS-018 | FE-01, BE-08 | not started |

### Cross track

| ID | Milestone | Check (done when) | Requirements | Depends on | Status |
|----|-----------|-------------------|--------------|------------|--------|
| X-01 | One-command run: the app container serves the Angular build and the API | `docker compose up --build` and `http://localhost:8090` shows the chat, and a message streams. Only the app port is published | NFR-DEP-001, 002, 003, 009, 012, NFR-TST-004; NFR-DEP-010, 011 | BE-03, FE-02 | not started |
| X-02 | End-to-end smoke test with the `fake` provider | One automated test sends a message, sees the stream, and stops one. The test suite runs offline and free | NFR-TST-001, 003; NFR-SEC-015 | all above | not started |

### Spec Kit features for this phase

Spec Kit numbers features in the order they are created, so only 001 is fixed. The names below are the plan; the number each gets is whatever comes next.

| Feature (name) | Milestones | Notes |
|----------------|-----------|-------|
| 001-backend-base | BE-01, BE-02, BE-03 | Done. The base everything else builds on |
| model-and-stream | BE-04, BE-05, BE-06, BE-07 | The core backend behavior. Needs no design, so it goes first |
| frontend-base | FE-01, FE-02 | Needs the Stitch wireframes first. Can run in parallel with the backend features |
| chat-ui | FE-03, FE-04, FE-05 | Starts after frontend-base. FE-04 needs BE-05 from model-and-stream |
| client-logging | BE-08, FE-06 | Both sides of frontend logging |
| one-command-run | X-01, X-02, BE-09 | Joins everything and proves it works |

### Phase exit criteria
- [ ] `docker compose up --build` starts the database and app, and the page loads at `http://localhost:8090`
- [ ] A message produces a streamed answer, and Stop keeps the partial text
- [ ] A second send to a running thread is rejected, and a retried send creates no duplicate
- [ ] Backend and frontend logs for one run share a request ID and contain no message text at INFO level
- [ ] With `LOG_LEVEL=DEBUG` the logs also show message text and prompts, and secrets are still masked
- [ ] A deliberately thrown frontend error appears in the backend log tagged `source=frontend`
- [ ] Setting `LLM_PROVIDER` to `fake`, `ollama`, `openai` or `anthropic` switches the model with no code change
- [ ] The automated tests run with `fake`, offline and free

---

## Phase MS2: Login, administration and saved threads (outline)

Requirements: FR-AUT-001 to 007; FR-ADM-001 to 013; FR-THR-001 to 005, 007, 008; FR-UIX-002 to 004, 007; NFR-SEC-001 to 004, 006 to 009; NFR-PRV-001, 003, 004; NFR-PRF-003, 004; NFR-ACC-004. Detailed when MS1 is nearly done.

| ID | Milestone (one line) | Track |
|----|----------------------|-------|
| BE-10 | Users table, password hashing, first-admin seed command | BE |
| BE-11 | Login, logout, refresh sessions, cookies, CSRF, login throttling | BE |
| BE-12 | Replace the development user with the logged-in user, user-scoped data access, isolation tests | BE |
| BE-13 | Admin creates a user and an invite link; accept-invite sets the password | BE |
| BE-14 | Admin list, edit, disable and enable, delete, self-protection rules, audit log | BE |
| BE-15 | Threads API: list with paging, open, rename, delete, search | BE |
| FE-07 | Login page and session handling (route guards, expired session keeps the draft) | FE |
| FE-08 | Accept-invite page | FE |
| FE-09 | Recents in the sidebar, open, rename, delete | FE |
| FE-10 | Admin users page: list, search, filters, edit | FE |
| FE-11 | Create-user dialog and the show-once invite link dialog | FE |

Phase exit criteria
- [ ] An admin creates a user and receives a one-time invite link, and the user sets a password and logs in
- [ ] A user sees only their own threads, and another user's thread URL returns not found
- [ ] A disabled user is signed out and cannot log in
- [ ] An admin cannot open any user's chats
- [ ] Recents lists, renames and deletes threads, and reopening a thread restores its history

## Phase MS3: Agent loop, thinking and cost controls (outline)

Requirements: FR-AGT-001 to 005, 008; FR-THK-001 to 007; FR-USG-001 to 006; FR-ADM-014; FR-THR-006; FR-CHT-005, 006; NFR-SEC-013; NFR-OBS-008, 009; NFR-REL-003.

| ID | Milestone (one line) | Track |
|----|----------------------|-------|
| BE-16 | Agent loop with the `calculator` and `current_time` tools, 8-round and 20-second limits | BE |
| BE-17 | Thinking and tool-step events, saved with the message | BE |
| BE-18 | Usage recording, daily budget check, rate limit | BE |
| BE-19 | Title generation with structured output; regenerate and edit-last-message | BE |
| BE-20 | Admin usage view and global cap | BE |
| FE-12 | Thinking panel and tool chips, replayed when a thread is reopened | FE |
| FE-13 | Usage display and budget-exceeded message | FE |
| FE-14 | Regenerate and edit-last-message controls | FE |

Phase exit criteria
- [ ] A question that needs the calculator shows a tool chip and a thinking panel that collapses when the answer starts
- [ ] Reopening the thread replays the thinking and tool steps
- [ ] A user over budget gets a clear message and no model call is made
- [ ] A runaway loop stops at 8 rounds
- [ ] Reasoning behavior verified for the chosen provider (ASM-001)

## Phase MS4: Compaction (outline)

Requirements: FR-CMP-001 to 009; NFR-PRF-006; NFR-REL-007.

| ID | Milestone (one line) | Track |
|----|----------------------|-------|
| BE-21 | Token tracking and the context builder | BE |
| BE-22 | Automatic compaction at the threshold, with the failure fallback | BE |
| BE-23 | Manual `/compact` and the "context too large" message | BE |
| FE-15 | Compaction divider and the `/compact` command | FE |

Phase exit criteria
- [ ] A long thread compacts automatically at the threshold with a visible divider
- [ ] `/compact` works, and the interface still shows every message
- [ ] A forced compaction failure does not fail the turn

## Applies to every milestone

NFR-ACC-001, 002 (accessibility), NFR-MNT-001 (tests or manual checks for each requirement), NFR-MNT-005 (design choices recorded in the architecture document), NFR-MNT-006 and 007 (simple code), NFR-MNT-009 (the Postman collection in `postman/` is updated with every milestone that adds or changes an API route; constitution Principle X). These are checked in every milestone, not scheduled once.

## Later (not planned)

Long-term memory, tables and charts in answers, more tools.
