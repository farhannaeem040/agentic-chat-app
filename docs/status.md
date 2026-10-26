# Status

Rewritten at the end of every session. Keep it under one page. Do not copy task or milestone progress here, link to it.

**Last updated:** 2026-10-26

## Where we are
- Phase MS1. BE-01 to BE-03 are done ([roadmap](roadmap.md)): feature [`001-backend-base`](../specs/001-backend-base/spec.md) is merged to `main` (PRs #1 and #2).
- Feature [`002-model-and-stream`](../specs/002-model-and-stream/spec.md) (BE-04 to BE-07) is specified, clarified and planned. The design is in [plan.md](../specs/002-model-and-stream/plan.md), [research.md](../specs/002-model-and-stream/research.md), [data-model.md](../specs/002-model-and-stream/data-model.md), [contracts/](../specs/002-model-and-stream/contracts/) and [quickstart.md](../specs/002-model-and-stream/quickstart.md). No code yet.

## Done so far
- Documents, Spec Kit, constitution v1.0.0, roadmap with BE/FE/X milestones, GitHub repo `farhannaeem040/agentic-chat-app` (private).
- Feature 001 specified, planned, implemented, reviewed and merged (110 tests, ruff and `mypy --strict` clean).
- Feature 002: spec clarified on 2026-10-26 (a repeated client message ID gets `409 duplicate_message` with the existing IDs; a failed turn is left out of the model input). Plan written with the owner's instruction "readability over fewer lines".

## In progress
- `specs/002-model-and-stream/` is not committed yet, and the work is on `main`. Create branch `002-model-and-stream` before committing.

## Next step
1. Review the 002 plan and its open points (below).
2. Run `/speckit-tasks`, then `/speckit-analyze`, then `/speckit-implement`.

## Blockers and open questions
- 002 open points, each with a default in the plan ([plan.md, "Open Points for the Owner"](../specs/002-model-and-stream/plan.md#open-points-for-the-owner)):
  1. A fifth provider needs one `case` in code, while SRS FR-AGT-007 says "no code". Default: keep the `case`.
  2. Message length is counted in Unicode code points; FE-03 must count the same way. Default: code points.
  3. OpenAI and Anthropic model names and prices are looked up at implementation and checked in BE-09.
- Principle X (constitution v1.1.0) was applied from the owner's instructions, but `.specify/memory/constitution.md` is still v1.0.0 with principles I to IX. The amendment needs to be written and approved.
- Starlette warns that `httpx` with its test client is deprecated in favour of `httpx2`. Tests pass; switching is a one-line change once you agree.
- NFR-MNT-004 asks for lint and type checks in CI. They run locally only; CI arrives with X-02.
- Ollama model `qwen3.5:4b` is the default (owner's choice). `context_window` starts at 8192 in `models.yaml`; raise it if the laptop has the memory.
- Meaning of "ID": login identifier with optional email?
- Default usage limits (can wait until MS3).
- Wireframes from Google Stitch are not yet created ([ui/stitch-designs.md](ui/stitch-designs.md)); needed before FE-02.
