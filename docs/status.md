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
- Nothing. Feature 001 is built but **not committed**: everything since commit `93251bd` is in the working tree on branch `001-backend-base`.

## Next step
1. Review the 001 code, then commit and push (open a pull request to `main` if wanted).
2. Start the next feature: `003-model-and-stream` (BE-04 to BE-07) or `002-frontend-base` (FE-01, FE-02), which can run in parallel.

## Blockers and open questions
- Starlette now warns that `httpx` with its test client is deprecated in favour of `httpx2`. Tests pass; switching is a one-line change to `requirements-dev.txt` once you agree (the plan names `httpx`).
- NFR-MNT-004 asks for lint and type checks in CI. They run locally only; CI arrives with X-02.
- Decided 2026-10-24: a refused CORS preflight never gets `Access-Control-Allow-Origin`, though Starlette still sends its fixed method and header lists (recorded in architecture.md section 6 and the 001 contract).
- Which model or provider first (suggested: Ollama)? Needs laptop RAM and GPU to suggest a model. Needed for BE-04.
- Meaning of "ID": login identifier with optional email?
- Default usage limits (can wait until MS3).
- Wireframes from Google Stitch are not yet created ([ui/stitch-designs.md](ui/stitch-designs.md)); needed before FE-02.
