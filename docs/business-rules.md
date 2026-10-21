# Business rules

Shared rules that apply across features. Each has a stable ID and is referenced by specs and tests.
The canonical wording is kept here. [requirements.md](requirements.md) refers to these IDs.

Parent: [product brief](product-brief.md)

| ID | Rule | Enforced by (examples) |
|----|------|------------------------|
| BR-001 | The system is closed: only users created by an Admin exist. There is no self-registration. | FR-ADM-001, FR-ADM-002 |
| BR-002 | Each user has exactly one role: Admin or User. | FR-ADM-002, FR-ADM-008 |
| BR-003 | Admins manage accounts and budgets but cannot read any user's threads or messages. | NFR-SEC-008, NFR-PRV-001 |
| BR-004 | The daily token budget is checked before a run starts. | FR-USG-002 |
| BR-005 | A thread has at most one active run at a time. | FR-CHT-009 |
| BR-006 | Application tables are the source of truth for conversation state. The agent graph is rebuilt from them on every turn. No checkpointer is used in v1. | architecture.md |
| BR-007 | The interface shows the full history. The model receives the compacted context. | FR-CMP-001, FR-CMP-007 |
| BR-008 | An invite link is shown exactly once, at creation or regeneration, and can never be retrieved again. Only its hash is stored. | FR-ADM-003, NFR-SEC-007 |

Adding a rule: give it the next free ID, state it in one sentence, and name the requirement that enforces it.
