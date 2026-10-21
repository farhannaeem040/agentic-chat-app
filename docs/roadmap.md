# Roadmap

Parent: [product brief](product-brief.md). Requirements: [requirements.md](requirements.md).

A milestone is done when its exit criteria are verified, not when a task list is ticked. Task completion lives only in each
`specs/NNN-.../tasks.md`. This file holds milestone status and exit criteria. Plan only the current and next milestone in detail.

Status values: not started, in progress, done.

## MS1: Streaming chat. Status: not started

**Goal:** A user can send a message and watch a streamed answer from the configured model, stop it, and see traceable logs, all
started with one command.
**Requirements:** FR-CHT-001 to 004, 007 to 014; FR-AGT-006, 007, 009; FR-UIX-001, 005, 006, 008; NFR-TST-001, 002, 004; NFR-DEP-001 to 010, 012; NFR-OBS-001 to 007, 011 to 017
**Specs:** 001-streaming-chat
**Depends on:** none
**Exit criteria:**
- [ ] `docker compose up --build` starts the database and app, and the page loads at `http://localhost:8080`
- [ ] A message produces a streamed answer, and Stop keeps the partial text
- [ ] A second send to a running thread is rejected, and a retried send creates no duplicate
- [ ] Backend and frontend logs for one run share a request ID and contain no message text at INFO level
- [ ] With `LOG_LEVEL=DEBUG` the logs also show the message text and prompts, and secrets are still masked
- [ ] A deliberately thrown frontend error appears in the backend log tagged `source=frontend`
- [ ] Setting `LLM_PROVIDER` to `fake`, `ollama`, `openai` or `anthropic` switches the model with no code change
- [ ] The automated tests run with `fake`, offline and free

## MS2: Login, administration and saved threads. Status: not started

**Goal:** Admin-created users can log in, chat, and find their own conversations later.
**Requirements:** FR-AUT-001 to 007; FR-ADM-001 to 013; FR-THR-001 to 005, 007, 008; FR-UIX-002 to 004, 007; auth and isolation NFRs
**Specs:** 002-auth-admin-threads (may be split into 002 and 003 if it grows)
**Depends on:** MS1
**Exit criteria:**
- [ ] An admin creates a user and receives a one-time invite link, and the user sets a password and logs in
- [ ] A user sees only their own threads, and another user's thread URL returns not found
- [ ] A disabled user is signed out and cannot log in
- [ ] An admin cannot open any user's chats
- [ ] Recents lists, renames and deletes threads, and reopening a thread restores its history

## MS3: Agent loop, thinking and cost controls. Status: not started

**Goal:** The assistant uses tools, shows its thinking, and spending is limited per user.
**Requirements:** FR-AGT-001 to 005, 008; FR-THK-001 to 007; FR-USG-001 to 006; FR-ADM-014; FR-THR-006; FR-CHT-005, 006
**Specs:** to be created
**Depends on:** MS2
**Exit criteria:**
- [ ] A question that needs the calculator shows a tool chip and a thinking panel that collapses when the answer starts
- [ ] Reopening the thread replays the thinking and tool steps
- [ ] A user over budget gets a clear message and no model call is made
- [ ] A runaway loop stops at 8 rounds
- [ ] Reasoning summaries verified against the configured model (ASM-001)

## MS4: Compaction. Status: not started

**Goal:** Long conversations keep working when the context window fills.
**Requirements:** FR-CMP-001 to 009
**Specs:** to be created
**Depends on:** MS3
**Exit criteria:**
- [ ] A long thread compacts automatically at the threshold with a visible divider
- [ ] `/compact` works, and the interface still shows every message
- [ ] A forced compaction failure does not fail the turn

## Later (not planned)

Long-term memory, tables and charts in answers, more tools.
