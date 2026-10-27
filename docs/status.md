# Status

Rewritten at the end of every session. Keep it under one page. Do not copy task or milestone progress here, link to it.

**Last updated:** 2026-10-27

## Where we are
- Phase MS1. BE-01 to BE-07 are done ([roadmap](roadmap.md)).
- Feature [`002-model-and-stream`](../specs/002-model-and-stream/spec.md) is implemented: all 75 [tasks](../specs/002-model-and-stream/tasks.md) checked off. The backend picks its model from `LLM_PROVIDER` and `backend/config/models.yaml` (Ollama `qwen3.5:4b` by default), streams answers on `POST /api/v1/chat/stream`, saves threads and messages, stops runs on `POST /api/v1/threads/{id}/stop`, and repairs interrupted runs at startup.
- 278 automated tests pass offline in about 25 seconds with the `fake` provider; ruff, format check and `mypy --strict` are clean. FR-to-test map and the manual check results (fake and a real Ollama answer): [test-coverage.md](../specs/002-model-and-stream/test-coverage.md).

## Done so far
- Documents, Spec Kit, constitution (now v1.2.0), roadmap, GitHub repo `farhannaeem040/agentic-chat-app` (private).
- Feature 001 merged (PRs #1 and #2). Feature 002 specified, clarified, planned, analysed and implemented.
- 2026-10-27: Postman collection added in [postman/](../postman/) with every route (health, chat stream, stop), descriptions, saved examples and tests; constitution v1.2.0 adds Principle X (route docstrings, and the collection updated with every route change), SRS NFR-MNT-009, a Spec Kit tasks-template item, and notes in CLAUDE.md, the project-context skill, README and the roadmap.
- 2026-10-27: constitution amended to v1.1.0 (Principle V): `.env.example` removed; configuration lives only in the local, git-ignored `.env`, and keys are documented in each feature's `contracts/configuration.md` (SRS NFR-SEC-012, NFR-DEP-008, NFR-DEP-010 updated).
- 2026-10-26 owner decisions: a fifth provider needs one `case` in `app/llm/providers.py` (SRS FR-AGT-007 updated); message length counts Unicode code points (spec FR-011 updated).

## In progress
- Feature 002 is **not committed**. The work is on `main` (the spec and plan were committed there in `07f9925`); branch `002-model-and-stream` exists but points at `de7a95b`. Move the work to the branch before committing.

## Next step
1. Review the 002 code, then commit on `002-model-and-stream` and open a pull request to `main`.
2. Run the app for real: `docker compose up --build` with your local `.env`, then follow [quickstart.md](../specs/002-model-and-stream/quickstart.md). The first start applies migration `0002` to the development database.
3. Next milestones: BE-08 (client log endpoint) and BE-09 (real answer through each provider you have a key for).

## Blockers and open questions
- Small changes outside the plan, made during implementation: `types-PyYAML` added to `requirements-dev.txt` (mypy needs it); ruff rule SIM108 turned off in `pyproject.toml` (it pushes one-line conditionals, against the readability rule); `core/masking.py` gained `add_secret()`, because `register_secrets()` replaces the list and would have dropped the database password from masking.
- BE-09 checks: whether `output_limit: 2048` is enough for `claude-opus-5-5` (its thinking counts toward the limit), and whether OpenAI and Anthropic return reasoning through LangChain (ASM-001).
- Principle X is now written in the constitution (v1.2.0). The 002 spec and plan still call it "v1.1.0 pending"; that wording is historical.
- Starlette warns that `httpx` with its test client is deprecated in favour of `httpx2`. Tests pass; switching is a one-line change once you agree.
- NFR-MNT-004 asks for lint and type checks in CI. They run locally only; CI arrives with X-02.
- Meaning of "ID": login identifier with optional email? Default usage limits (MS3). Stitch wireframes ([ui/stitch-designs.md](ui/stitch-designs.md)) are needed before FE-02.
