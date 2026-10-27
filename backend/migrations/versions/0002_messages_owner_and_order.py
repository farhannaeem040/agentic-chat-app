"""messages owner and order: messages.owner_id, messages.seq, client message ID unique per owner

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-26 02:07:39.504287

Generated with --autogenerate, then edited by hand (specs/002-model-and-stream/data-model.md):
1. Add owner_id as nullable, because the development database may already hold messages.
2. Fill it in from each message's thread.
3. Make it not null and add its foreign key.
4. Add seq as an identity column; PostgreSQL numbers the existing rows when the column is added.
5. Swap the per-thread client ID constraint for a per-owner one, and add the history index.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Give every message its owner and an insert-order number, and make client IDs unique per owner.

    Input: none (Alembic runs it inside the upgrade transaction). Output: none; afterwards
    SELECT owner_id, seq FROM messages returns the thread's owner and an increasing number for every row.
    """
    # Steps 1 to 3: owner_id, filled from the thread before it becomes required.
    op.add_column("messages", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE messages SET owner_id = threads.owner_id FROM threads WHERE messages.thread_id = threads.id")
    op.alter_column("messages", "owner_id", nullable=False)
    op.create_foreign_key("fk_messages_owner_id_users", "messages", "users", ["owner_id"], ["id"])

    # Step 4: seq, numbered by the database (like IDENTITY(1,1)); existing rows get numbers at once.
    op.add_column("messages", sa.Column("seq", sa.BigInteger(), sa.Identity(always=False), nullable=False))

    # Step 5: unique per owner instead of per thread, and the index for reading a thread in order.
    op.drop_constraint("uq_messages_thread_client_message_id", "messages", type_="unique")
    op.create_unique_constraint("uq_messages_owner_client_message_id", "messages", ["owner_id", "client_message_id"])
    op.create_index("ix_messages_thread_seq", "messages", ["thread_id", "seq"], unique=False)


def downgrade() -> None:
    """Kept as generated; not run or tested (001 plan, "What We Decided NOT to Add")."""
    op.drop_index("ix_messages_thread_seq", table_name="messages")
    op.drop_constraint("uq_messages_owner_client_message_id", "messages", type_="unique")
    op.create_unique_constraint("uq_messages_thread_client_message_id", "messages", ["thread_id", "client_message_id"])
    op.drop_column("messages", "seq")
    op.drop_constraint("fk_messages_owner_id_users", "messages", type_="foreignkey")
    op.drop_column("messages", "owner_id")
