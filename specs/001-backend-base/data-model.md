# Data Model: Backend Base

Defined as SQLAlchemy models in `backend/app/db/models.py` and created by the Alembic revision `backend/migrations/versions/0001_initial.py` (FR-024 to FR-026). Columns follow [architecture.md section 5](../../docs/architecture.md); later features change the models and add a new revision.

## Conventions

- **Models are the source of the schema.** Each table is one class on `Base(DeclarativeBase)`, with typed columns (`Mapped[...]`) and its constraints in `__table_args__`. Alembic generates revisions from them; every generated revision is read and corrected by hand before commit.
- **Primary keys** are `uuid`, generated in Python with `default=uuid.uuid4` (like `Guid.NewGuid()`), so an object has its ID before it is saved.
- **Times** are `timestamptz` (`DateTime(timezone=True)`), with `server_default=func.now()`, stored in UTC.
- **Small fixed value sets** use `text` plus a named `CheckConstraint`, not PostgreSQL enum types, because a check is easier to change in a later revision. In Python they are plain `str` columns.
- **Every foreign key is declared** (NFR-REL-006). Indexes beyond primary keys and unique constraints are added with the queries that need them.
- **Relationships** exist only where a query will use them, and all use `lazy="raise"`: loading is always explicit with `selectinload(...)`.
- **Constraint names** are set explicitly (for example `ck_messages_role`, `uq_messages_thread_client_message_id`) so error messages and later revisions refer to stable names.
- A merged revision file is never edited. Fixes are new revisions.

## alembic_version

Created and maintained by Alembic. One row, one column `version_num`, holding the current revision (`0001` after this feature).

## User (`users`), minimal

| Attribute | Column type | Rules |
|-----------|-------------|-------|
| `id` | uuid | Primary key |
| `login_identifier` | text | Not null. Unique regardless of letter case: unique index `ux_users_login_identifier_lower` on `lower(login_identifier)` |
| `display_name` | text | Not null |
| `created_at` | timestamptz | Not null, server default `now()` |

No relationships in this feature (`User.threads` is not defined; see plan, "not added").

**Development user** (inserted by `0001_initial.py`; Alembic never runs a revision twice):

| id | login_identifier | display_name |
|----|------------------|--------------|
| `00000000-0000-0000-0000-000000000001` | `dev` | `Development User` |

The id is the constant `DEV_USER_ID` in `app/db/models.py`, for BE-06 and tests. MS2 (BE-10) adds password hash, role, status, email and budget in a new revision. What happens to a user's threads on user deletion is decided then.

## Thread (`threads`)

| Attribute | Column type | Rules |
|-----------|-------------|-------|
| `id` | uuid | Primary key |
| `owner_id` | uuid | Not null. Foreign key to `users.id` (no cascade yet; MS2 decides) |
| `title` | text | Nullable until a title is generated or set |
| `title_source` | text | Nullable. `ck_threads_title_source`: null or `'generated'`, `'user'` |
| `created_at` | timestamptz | Not null, server default `now()` |
| `last_activity_at` | timestamptz | Not null, server default `now()` |

Relationships:
- `owner: User`, many-to-one, `lazy="raise"`.
- `messages: list[Message]`, one-to-many, `lazy="raise"`, `back_populates="thread"`, `passive_deletes=True` (the database's `ON DELETE CASCADE` deletes them; the ORM does not load them first).

## Message (`messages`)

| Attribute | Column type | Rules |
|-----------|-------------|-------|
| `id` | uuid | Primary key |
| `thread_id` | uuid | Not null. Foreign key to `threads.id`, `ON DELETE CASCADE` |
| `role` | text | Not null. `ck_messages_role`: `'user'` or `'assistant'` |
| `text` | text | Not null, default `''` (an assistant message starts empty while streaming) |
| `status` | text | Not null, default `'complete'`. `ck_messages_status`: `'streaming'`, `'complete'`, `'stopped'`, `'error'` (FR-CHT-011) |
| `client_message_id` | uuid | Nullable. Set for messages sent by the browser (FR-CHT-010) |
| `thinking_text` | text | Nullable |
| `prompt_version` | text | Nullable |
| `model` | text | Nullable |
| `created_at` | timestamptz | Not null, server default `now()` |

Constraint `uq_messages_thread_client_message_id`: `UNIQUE (thread_id, client_message_id)`. PostgreSQL treats nulls as distinct, so assistant messages without a client ID never collide.

Relationship: `thread: Thread`, many-to-one, `lazy="raise"`, `back_populates="messages"`.

## Relationships

```text
users 1 ──< threads 1 ──< messages
         (owner_id, required)   (thread_id, cascade delete)
```

## State: message status

Allowed values only; transitions are enforced by the chat features (BE-06, BE-07), not by this feature.

```text
streaming ──> complete
          ──> stopped
          ──> error
```

## Query Rules for Later Features

- Query functions live in `app/db/` modules (for example `db/threads.py`) and take `session` and `user_id` as their first parameters. Every query on user-owned data filters by `user_id`; another user's row returns `None` like a missing one (Principle IV, NFR-SEC-008).
- Related rows are loaded with `selectinload(...)` in the query that needs them. Touching an unloaded relationship raises an error by design.

## Rules Checked by Tests

| Rule | Spec |
|------|------|
| Empty database → all three tables, one development user, `alembic_version` = `0001` | US4 scenario 1 |
| Second run applies nothing and keeps one development user | US4 scenario 2, FR-026 |
| The models and the migrated database match: Alembic's autogenerate comparison finds no differences | FR-023 (guards against a model change without a revision) |
| Deleting a thread deletes its messages | FR-025 |
| A message with a non-existent thread is rejected | FR-025 |
| Same `client_message_id` twice in one thread is rejected; same ID in two threads is allowed | FR-025 |
| *Changed by feature 002:* revision 0002 makes the client message ID unique per owner, so the same ID in two threads of one user is now rejected ([002 data-model](../002-model-and-stream/data-model.md)) | 002 FR-020 |
| A thread without an owner or with an unknown owner is rejected | FR-026 |
| `DEV` and `dev` cannot both exist as login identifiers | FR-026 |
| Invalid `role`, `status` or `title_source` values are rejected | Data integrity |
| Accessing `thread.messages` without `selectinload` raises an error | Explicit loading rule |
| A failing revision leaves no partial change and stops startup | FR-023 |
