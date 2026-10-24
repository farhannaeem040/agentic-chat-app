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
    """Create the async engine and the session factory. Called once when the app starts.

    Input: the settings, for example with postgres_host="db". Output: none; afterwards new_session() works.
    No connection is opened here; the pool connects on first use.
    """
    global _engine, _session_factory  # assign the module-level variables, not new local ones
    # _engine = AsyncEngine(postgresql+psycopg://chatapp:***@db:5432/chatapp)
    _engine = create_async_engine(
        settings.async_database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": DB_TIMEOUT_SECONDS},
    )
    # expire_on_commit=False: objects stay readable after commit, as EF entities do after SaveChanges.
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)  # _session_factory() -> AsyncSession


async def dispose_engine() -> None:
    """Close every pooled connection and forget the engine. Called once when the app stops.

    Output: none; afterwards ping_database() returns False and new_session() raises.
    """
    global _engine, _session_factory  # assign the module-level variables, not new local ones
    if _engine is not None:  # None when the app never started
        await _engine.dispose()  # closes the pooled connections
    _engine = None  # ping_database() now returns False
    _session_factory = None  # new_session() now raises RuntimeError


def new_session() -> AsyncSession:
    """A session for one business operation: `async with new_session() as session:`.

    Output: a new AsyncSession on the shared engine. Raises RuntimeError if init_engine() has not run.
    """
    if _session_factory is None:  # called before startup, for example from a script
        raise RuntimeError("init_engine() must be called before new_session()")
    return _session_factory()  # AsyncSession(bind=_engine)


async def ping_database() -> bool:
    """True when the database answers SELECT 1 within the timeout. Used by /readyz.

    Output: True when the database is up; False when it is down, slower than 2 seconds, or the engine is not started.
    """
    if _engine is None:  # init_engine() has not run
        return False
    try:
        await asyncio.wait_for(_select_one(_engine), timeout=DB_TIMEOUT_SECONDS)  # gives up after 2 seconds
    except Exception:  # TimeoutError, or a connection error such as "connection refused"
        return False
    return True


async def _select_one(engine: AsyncEngine) -> None:
    """Run SELECT 1 on a pooled connection. Input: the engine. Output: none; raises if the database fails."""
    async with engine.connect() as connection:  # borrows a connection and returns it to the pool afterwards
        await connection.execute(text("SELECT 1"))  # the cheapest query that proves the database answers


def wait_for_database(settings: Settings) -> bool:
    """Retry a plain connection every second until DB_STARTUP_WAIT_SECONDS have passed.

    Input: the settings, for example with db_startup_wait_seconds=30.
    Output: True as soon as a connection succeeds, False after 30 seconds without one.
    """
    deadline = time.monotonic() + settings.db_startup_wait_seconds  # deadline = now + 30 seconds
    while True:  # ends through one of the two returns below
        if _can_connect(settings):  # the database accepted a connection
            return True
        if time.monotonic() >= deadline:  # 30 seconds have passed
            return False
        # {"message": "waiting for database", "host": "db"}; never the password
        logger.info("waiting for database", extra={"data": {"host": settings.postgres_host}})
        time.sleep(1)  # wait one second before the next try


def _can_connect(settings: Settings) -> bool:
    """Try one plain psycopg connection and close it.

    Input: the settings, for example host "db", port 5432. Output: True when it connects, False on any psycopg error.
    """
    try:
        # psycopg.connect(host="db", port=5432, dbname="chatapp", user="chatapp", password="example-pw", ...)
        connection = psycopg.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            dbname=settings.postgres_db,
            user=settings.postgres_user,
            password=settings.postgres_password.get_secret_value(),
            connect_timeout=DB_TIMEOUT_SECONDS,
        )
    except psycopg.Error:  # for example "connection refused" while the database container starts
        return False
    connection.close()  # only a test connection: close it at once
    return True
