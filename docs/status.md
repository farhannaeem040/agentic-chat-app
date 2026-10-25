# Status

Rewritten at the end of every session. Keep it under one page. Do not copy task or milestone progress here, link to it.

**Last updated:** 2026-10-24

## Where we are
- Phase MS1. BE-01, BE-02 and BE-03 are done ([roadmap](roadmap.md)): feature [`001-backend-base`](../specs/001-backend-base/spec.md) is implemented, all 58 [tasks](../specs/001-backend-base/tasks.md) checked off.
- The backend runs with `docker compose up --build`: configuration checked at startup, `/healthz` and `/readyz`, JSON logs with request IDs and masking, security headers, PostgreSQL with Alembic migration `0001` (`users` with the development user, `threads`, `messages`).
- 110 automated tests pass offline in about 4 seconds; ruff, format check and `mypy --strict` are clean. FR-to-test map: [test-coverage.md](../specs/001-backend-base/test-coverage.md).

## Done so far
- Documents, Spec Kit, constitution v1.0.0, roadmap with BE/FE/X milestones, GitHub repo `farhannaeem040/agentic-chat-app` (private).
- Feature 001 specified, clarified, planned (layers, SQLAlchemy, Alembic), analysed and implemented.

## In progress
- Feature 001 is committed on branch `001-backend-base` (last commit `5320c50`).
- Not committed: Principle X documentation pass over `backend/` (Workflow, Returns and sample blocks on route handlers, docstrings and example-value comments in `app/core`, `app/db` and `migrations`, one-line docstrings on tests). Comments and docstrings only; the code with docstrings removed parses to the same AST as `5320c50`. 110 tests, ruff and mypy pass as before.

- Not committed: FR-021 amended (2026-10-25). The database is published on `127.0.0.1:5434` for pgAdmin (5433 is taken by a local PostgreSQL install); spec, SRS, plan, research, quickstart, architecture and `.env.example` updated. Convergence T059 to T062 done: the development log now keeps 5 files in total (`backend.log` plus 4 backups, FR-010). 110 tests, ruff and mypy pass.

## Next step
1. Review the 001 code, then commit and push (open a pull request to `main` if wanted).
2. Start the next feature: `model-and-stream` (BE-04 to BE-07), which Spec Kit will number `002`. `frontend-base` (FE-01, FE-02) waits for the Stitch wireframes.

## Blockers and open questions
- Principle X (constitution v1.1.0) was applied from the owner's instructions, but `.specify/memory/constitution.md` is still v1.0.0 with principles I to IX. The amendment needs to be written and approved.
- Starlette now warns that `httpx` with its test client is deprecated in favour of `httpx2`. Tests pass; switching is a one-line change to `requirements-dev.txt` once you agree (the plan names `httpx`).
- NFR-MNT-004 asks for lint and type checks in CI. They run locally only; CI arrives with X-02.
- Decided 2026-10-24: a refused CORS preflight never gets `Access-Control-Allow-Origin`, though Starlette still sends its fixed method and header lists (recorded in architecture.md section 6 and the 001 contract).
- Which model or provider first (suggested: Ollama)? Needs laptop RAM and GPU to suggest a model. Needed for BE-04.
- Meaning of "ID": login identifier with optional email?
- Default usage limits (can wait until MS3).
- Wireframes from Google Stitch are not yet created ([ui/stitch-designs.md](ui/stitch-designs.md)); needed before FE-02.
