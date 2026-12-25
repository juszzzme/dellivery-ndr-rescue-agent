"""Async Alembic environment configured from app.config.Settings."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings, normalize_database_url
from app.db.models import Base
from app.db.session import with_db_retry

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url_and_connect_args() -> tuple[str, dict]:
    raw_url = config.get_main_option("sqlalchemy.url") or (
        get_settings().database_url.get_secret_value()
    )
    return normalize_database_url(raw_url)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (SQL script emission without a DB connection)."""
    url, _ = _get_url_and_connect_args()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode using an async engine with Neon cold-wake retry."""
    url, connect_args = _get_url_and_connect_args()
    connectable = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    try:

        async def _connect_and_migrate() -> None:
            async with connectable.connect() as connection:
                await connection.run_sync(do_run_migrations)

        await with_db_retry(_connect_and_migrate)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
