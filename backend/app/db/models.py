"""Database models: the tables, their columns and constraints (data-model.md).

The models are the source of the schema. Alembic generates revisions from them; every revision is reviewed by hand.
"""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# The built-in development user, inserted by revision 0001. BE-06 uses it as the owner of new threads.
DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


# The model part of a DbContext: entity classes register on it.
class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    # Mapped[...] plus mapped_column(...) is an entity property and its fluent-API configuration on one line.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)  # like Guid.NewGuid()
    login_identifier: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Unique regardless of letter case: "DEV" and "dev" cannot both exist. Declared after the class
# because it needs the column itself, not just its name.
Index("ux_users_login_identifier_lower", func.lower(User.login_identifier), unique=True)


class Thread(Base):
    __tablename__ = "threads"
    __table_args__ = (
        CheckConstraint(
            "title_source IS NULL OR title_source IN ('generated', 'user')", name="ck_threads_title_source"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # No cascade yet: what happens to a deleted user's threads is decided in MS2.
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str | None] = mapped_column(Text)
    title_source: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # lazy="raise": a navigation property with lazy loading off. Touching it unloaded throws;
    # load it explicitly with selectinload(...), like .Include() in EF Core.
    owner: Mapped[User] = relationship(lazy="raise")
    # passive_deletes: the database's ON DELETE CASCADE removes messages; the ORM does not load them first.
    messages: Mapped[list["Message"]] = relationship(lazy="raise", back_populates="thread", passive_deletes=True)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        CheckConstraint("status IN ('streaming', 'complete', 'stopped', 'error')", name="ck_messages_status"),
        # A client message ID is unique per user, in every thread (002 FR-020). PostgreSQL treats NULLs as
        # distinct, so assistant messages, which have no client ID, never collide.
        UniqueConstraint("owner_id", "client_message_id", name="uq_messages_owner_client_message_id"),
        # The history query reads one thread's messages in seq order.
        Index("ix_messages_thread_seq", "thread_id", "seq"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    thread_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("threads.id", ondelete="CASCADE"))
    # Always the thread's owner. Kept on the message so "unique per user" can be a database constraint.
    # No cascade yet, like threads.owner_id: what happens on user deletion is decided in MS2.
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", name="fk_messages_owner_id_users"))
    # Insert order, numbered by the database: an identity column, like IDENTITY(1,1) in SQL Server.
    # Both messages of a turn share one now() in created_at, so seq is what orders them.
    seq: Mapped[int] = mapped_column(BigInteger, Identity())
    role: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text, server_default="")  # an assistant message starts empty
    status: Mapped[str] = mapped_column(Text, server_default="complete")
    client_message_id: Mapped[uuid.UUID | None] = mapped_column()
    thinking_text: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    thread: Mapped[Thread] = relationship(lazy="raise", back_populates="messages")
