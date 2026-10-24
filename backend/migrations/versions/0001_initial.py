"""initial: users (with the development user), threads, messages

Revision ID: 0001
Revises:
Create Date: 2026-10-24 14:05:32.560767

Generated with --autogenerate, then reviewed by hand (data-model.md). Added by hand: the development user.
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")  # app.db.models.DEV_USER_ID, frozen here


def upgrade() -> None:
    """Create users, threads and messages with their constraints, then insert the development user.

    Input: none (Alembic runs it inside the upgrade transaction). Output: none; afterwards
    SELECT login_identifier FROM users returns one row, "dev".
    """
    # users: id, login_identifier, display_name, created_at; `users` is kept for the insert below
    users = op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("login_identifier", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    # unique on lower(login_identifier): inserting "DEV" when "dev" exists fails
    op.create_index(
        "ux_users_login_identifier_lower", "users", [sa.literal_column("lower(login_identifier)")], unique=True
    )
    # threads: owner_id must name an existing user; title_source is NULL, 'generated' or 'user'
    op.create_table(
        "threads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("title_source", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "title_source IS NULL OR title_source IN ('generated', 'user')", name="ck_threads_title_source"
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    # messages: deleted with their thread; role 'user' or 'assistant'; status defaults to 'complete';
    # client_message_id is unique within a thread: a second message with the same ID in that thread is rejected
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.Text(), server_default="complete", nullable=False),
        sa.Column("client_message_id", sa.Uuid(), nullable=True),
        sa.Column("thinking_text", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        sa.CheckConstraint("status IN ('streaming', 'complete', 'stopped', 'error')", name="ck_messages_status"),
        sa.ForeignKeyConstraint(["thread_id"], ["threads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("thread_id", "client_message_id", name="uq_messages_thread_client_message_id"),
    )

    # Alembic never runs a revision twice, so this inserts exactly one development user.
    # row: id 00000000-0000-0000-0000-000000000001, login_identifier "dev", display_name "Development User"
    op.bulk_insert(users, [{"id": DEV_USER_ID, "login_identifier": "dev", "display_name": "Development User"}])


def downgrade() -> None:
    """Drop everything upgrade() created, children first so no foreign key blocks a drop.

    Input: none. Output: none; after `alembic downgrade base` only the empty alembic_version table is left.
    """
    op.drop_table("messages")  # first: it references threads
    op.drop_table("threads")  # next: it references users
    op.drop_index("ux_users_login_identifier_lower", table_name="users")  # the case-insensitive unique index
    op.drop_table("users")  # last: also removes the development user
