"""Async SQLAlchemy engine, session factory, and Neon cold-wake retry wrapper."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from sqlalchemy import event
from sqlalchemy.exc import (
    DBAPIError,
    DisconnectionError,
    IntegrityError,
    OperationalError,
    ProgrammingError,
)
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.config import get_settings, normalize_database_url

try:
    import asyncpg
    from asyncpg.exceptions import (
        CannotConnectNowError,
        ConnectionDoesNotExistError,
        PostgresConnectionError,
        TooManyConnectionsError,
    )

    _ASYNCPG_TRANSIENT: tuple[type[BaseException], ...] = (
        CannotConnectNowError,
        ConnectionDoesNotExistError,
        PostgresConnectionError,
        TooManyConnectionsError,
        asyncpg.InterfaceError,
    )
except ImportError:  # pragma: no cover - asyncpg is installed in runtime env
    _ASYNCPG_TRANSIENT = ()

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None

_TRANSIENT_MSG_MARKERS = (
    "connection is closed",
    "connection was closed",
    "connection does not exist",
    "connection reset",
    "server closed the connection",
    "cannot connect now",
    "unexpected eof",
    "broken pipe",
    "timeout",
    "temporarily unavailable",
)


def _is_transient_db_error(exc: BaseException) -> bool:
    """Return True when an exception indicates a retryable Neon cold-wake or TCP drop."""
    if isinstance(exc, (IntegrityError, ProgrammingError)):
        return False

    if isinstance(
        exc,
        (OSError, TimeoutError, ConnectionError, DisconnectionError, SATimeoutError),
    ):
        return True

    if _ASYNCPG_TRANSIENT and isinstance(exc, _ASYNCPG_TRANSIENT):
        return True

    if isinstance(exc, OperationalError):
        return True

    if isinstance(exc, DBAPIError):
        if exc.connection_invalidated:
            return True
        orig = getattr(exc, "orig", None)
        if orig is not None and _is_transient_db_error(orig):
            return True
        msg = str(exc).lower()
        return any(marker in msg for marker in _TRANSIENT_MSG_MARKERS)

    return False


async def with_db_retry[T](
    coro_factory: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 3,
    delays: tuple[float, ...] = (0.5, 1.5, 3.0),
) -> T:
    """Retry a DB coroutine on transient Neon cold-wake / dropped-connection failures.

    Args:
        coro_factory: Zero-arg callable producing a fresh awaitable per attempt.
        max_attempts: Total attempts before surfacing the error (default 3).
        delays: Backoff seconds between attempts (0.5s, 1.5s, 3.0s).
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")

    for attempt in range(1, max_attempts + 1):
        try:
            return await coro_factory()
        except Exception as exc:
            if attempt >= max_attempts or not _is_transient_db_error(exc):
                raise
            delay = delays[min(attempt - 1, len(delays) - 1)]
            logger.warning(
                "Transient DB error (%s) on attempt %d/%d; retrying in %.1fs",
                type(exc).__name__,
                attempt,
                max_attempts,
                delay,
            )
            await asyncio.sleep(delay)

    raise AssertionError("unreachable")  # pragma: no cover


def build_async_engine(database_url: str | None = None, *, echo: bool = False) -> AsyncEngine:
    """Create a configured AsyncEngine for either Neon PostgreSQL or local SQLite."""
    raw_url = database_url or get_settings().database_url.get_secret_value()
    normalized_url, connect_args = normalize_database_url(raw_url)

    if normalized_url.startswith("sqlite"):
        kwargs: dict[str, Any] = {
            "echo": echo,
            "connect_args": {"check_same_thread": False},
        }
        if ":memory:" in normalized_url:
            kwargs["poolclass"] = StaticPool
        engine = create_async_engine(normalized_url, **kwargs)

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_async_engine(
        normalized_url,
        echo=echo,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=240,
        connect_args=connect_args,
    )


def get_engine() -> AsyncEngine:
    """Lazily initialize and return the process-wide AsyncEngine."""
    global _engine
    if _engine is None:
        _engine = build_async_engine()
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Lazily initialize and return the process-wide async_sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def dispose_engine() -> None:
    """Dispose the process-wide engine (useful on app shutdown or test teardown)."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an AsyncSession (lazy — DB is never touched until queried)."""
    factory = get_session_factory()
    async with factory() as session:
        yield session
