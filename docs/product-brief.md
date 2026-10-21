# Product brief

**Product:** Agentic Chat Assistant (working name: agentic-chat-app)
**Owner:** Farhan Naeem
**Status:** Draft v1, 2026-10-21

Next documents: [SRS](srs.md), [architecture](architecture.md), [roadmap](roadmap.md).

## 1. Problem

Most internal chat tools either return a raw answer and stop, or hide what the assistant is doing. The goal is a chat
experience like ChatGPT or Claude: the user sees the assistant think, use tools and stream its answer, can come back to
earlier conversations, and the assistant copes when a conversation gets long. It also has to be safe to run for a small
group: every user has an account created by an administrator, their conversations are private, and model spending is
limited per user.

## 2. Users

| User | What they do |
|------|--------------|
| User | Logs in, chats, returns to past chats, sees their own usage. |
| Admin | Does everything a user does, and also invites and manages users and their budgets. An admin cannot read other users' chats. |

## 3. Goals for v1

1. A ChatGPT-like web chat: streamed answers, visible thinking and tool steps, Stop, regenerate, edit last message.
2. Saved conversations per user, listed under Recents in the sidebar.
3. An agent loop built with LangGraph that can call small, safe tools.
4. Automatic compaction when a conversation fills the model's context window.
5. Admin-managed accounts with one-time invite links.
6. Usage tracking and budgets so credit use is controlled.
7. Logging in both the browser and the server, traceable by request ID, with message content kept out of logs unless `LOG_LEVEL=DEBUG`.
8. Runs locally with one command (`docker compose up --build`).

## 4. Non-goals for v1

Long-term (cross-chat) memory, file or image upload, voice, sharing links, web search or any network tool, tables, charts
or SQL answers in chat, single sign-on, email sending, a model picker, dark theme, other languages, native mobile apps.
The full list is section 10 of [srs.md](srs.md).

## 5. How it is built

Angular single-page app, FastAPI backend with LangGraph, PostgreSQL, a configurable model provider (OpenAI, Claude, Ollama or another), Docker Compose. Visual style comes
from the Sentinel design system ([ui/design-system.md](ui/design-system.md)). Details are in
[architecture.md](architecture.md).

## 6. Milestones

Four phases, each split into small milestones by track (backend, frontend, cross). Every milestone has a check you can run
in minutes. The full list is in [roadmap.md](roadmap.md).

| Phase | Outcome |
|-------|---------|
| MS1 | Streaming chat, with the base in place (backend base, frontend base, logging, Compose) |
| MS2 | Login, admin user management, saved threads and Recents |
| MS3 | Agent loop with tools, thinking display, usage budgets |
| MS4 | Compaction |

## 7. How we work

Spec-driven development with Spec Kit. Foundation documents live in `docs/`. Each feature gets a folder in `specs/` with
a spec, a plan and tasks. `docs/status.md` records where we are. See [../CLAUDE.md](../CLAUDE.md).

## 8. Later ideas (not committed)

Long-term memory, tables and charts in answers (for example over a business database), more tools, a Memory page.
