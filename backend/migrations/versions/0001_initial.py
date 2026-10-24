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
    users = op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("login_identifier", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ux_users_login_identifier_lower", "users", [sa.literal_column("lower(login_identifier)")], unique=True
    )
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
    op.bulk_insert(users, [{"id": DEV_USER_ID, "login_identifier": "dev", "display_name": "Development User"}])


def downgrade() -> None:
    op.drop_table("messages")
    op.drop_table("threads")
    op.drop_index("ux_users_login_identifier_lower", table_name="users")
    op.drop_table("users")
