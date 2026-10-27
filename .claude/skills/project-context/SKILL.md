---
name: project-context
description: Start or wrap up a work session on the agentic chat app. Use at the start of a session to load project context in the right order, and at the end to update status, roadmap, tasks and decisions.
---

# Project context

Two modes. If the user says "start", "continue" or opens a new session, run **start**. If they say "wrap up", "finish",
"end session" or the task is complete, run **wrap-up**.

## Start mode
1. Read `docs/status.md`.
2. Read the current phase in `docs/roadmap.md` (only that one) and find the next small milestone (BE-xx, FE-xx or X-xx) that is not done.
3. Read the active feature folder named in the status: `spec.md`, `plan.md`, `tasks.md`.
4. Read `docs/srs.md` or `docs/architecture.md` only when the next task touches them.
5. Read `.specify/memory/constitution.md` last, if it exists. Its rules always apply and override everything read before.
6. Report in at most five lines: current small milestone, active feature, last thing done, the next step, any blockers. Then wait for instructions.

## Wrap-up mode
1. Rewrite `docs/status.md` (under one page): date, small milestone(s) and feature, what was done, what is half-done or uncommitted, the next concrete step, blockers.
   Link to progress, do not copy it.
2. Tick finished tasks in the active `tasks.md`. This file is the only place task completion is recorded.
3. In `docs/roadmap.md`, tick exit criteria that are now verified, and update the status of each small milestone only if it changed.
4. If the work changed what the system should do, say which requirement in `docs/srs.md` needs updating. Do not edit requirements without the owner's approval.
5. Show the owner a short summary of what was changed. Do not commit unless asked.

## Rules
- Do not invent requirements. If a spec and the code disagree, stop and ask.
- When the work added, removed or changed an API route, update the Postman collection in `postman/` (description, saved examples, tests) before wrap-up (constitution Principle X).
- Keep one source for each fact: tasks in `tasks.md`, small-milestone status in `roadmap.md`, requirements and business rules in `srs.md`.
