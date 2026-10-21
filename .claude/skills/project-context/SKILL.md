---
name: project-context
description: Start or wrap up a work session on the agentic chat app. Use at the start of a session to load project context in the right order, and at the end to update status, roadmap, tasks and decisions.
---

# Project context

Two modes. If the user says "start", "continue" or opens a new session, run **start**. If they say "wrap up", "finish",
"end session" or the task is complete, run **wrap-up**.

## Start mode
1. Read `docs/status.md`.
2. Read the current milestone entry in `docs/roadmap.md` (only that one).
3. Read the active feature folder named in the status: `spec.md`, `plan.md`, `tasks.md`.
4. Read `.specify/memory/constitution.md` if it exists.
5. Read `docs/requirements.md`, `docs/architecture.md`, `docs/business-rules.md` or `docs/decisions.md` only when the next task touches them.
6. Report in at most five lines: current milestone, active feature, last thing done, the next step, any blockers. Then wait for instructions.

## Wrap-up mode
1. Rewrite `docs/status.md` (under one page): date, milestone and feature, what was done, what is half-done or uncommitted, the next concrete step, blockers.
   Link to progress, do not copy it.
2. Tick finished tasks in the active `tasks.md`. This file is the only place task completion is recorded.
3. In `docs/roadmap.md`, tick exit criteria that are now verified, and update the milestone status only if it changed.
4. Append any decision made this session to `docs/decisions.md` with the next free ID, the reason and alternatives.
5. If the work changed what the system should do, say which requirement in `docs/requirements.md` needs updating. Do not edit requirements without the owner's approval.
6. Show the owner a short summary of what was changed. Do not commit unless asked.

## Rules
- Do not invent requirements. If a spec and the code disagree, stop and ask.
- Keep one source for each fact: tasks in `tasks.md`, milestone status in `roadmap.md`, requirements in `requirements.md`.
