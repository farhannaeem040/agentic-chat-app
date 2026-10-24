"""Database engine and sessions: created once at startup, used by services."""

import asyncio
import logging
import time

import psycopg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings

DB_TIMEOUT_SECONDS = 2

logger = logging.getLogger("app.startup")

# Set once by init_engine(). Like registering a DbContext factory once at startup.
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_engine(settings: Settings) -> None:
    global _engine, _session_factory
    _engine = create_async_engine(
        settings.async_database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": DB_TIMEOUT_SECONDS},
    )
    # expire_on_commit=False: objects stay readable after commit, as EF entities do after SaveChanges.
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


def new_session() -> AsyncSession:
    """A session for one business operation: `async with new_session() as session:`."""
    if _session_factory is None:
        raise RuntimeError("init_engine() must be called before new_session()")
    return _session_factory()


async def ping_database() -> bool:
    """True when the database answers SELECT 1 within the timeout. Used by /readyz."""
    if _engine is None:
        return False
    try:
        await asyncio.wait_for(_select_one(_engine), timeout=DB_TIMEOUT_SECONDS)
    except Exception:
        return False
    return True


async def _select_one(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


def wait_for_database(settings: Settings) -> bool:
    """Retry a plain connection every second until DB_STARTUP_WAIT_SECONDS have passed."""
    deadline = time.monotonic() + settings.db_startup_wait_seconds
    while True:
        if _can_connect(settings):
            return True
        if time.monotonic() >= deadline:
            return False
        logger.info("waiting for database", extra={"data": {"host": settings.postgres_host}})
        time.sleep(1)


def _can_connect(settings: Settings) -> bool:
    try:
        connection = psycopg.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            dbname=settings.postgres_db,
            user=settings.postgres_user,
            password=settings.postgres_password.get_secret_value(),
            connect_timeout=DB_TIMEOUT_SECONDS,
        )
    except psycopg.Error:
        return False
    connection.close()
    return True
