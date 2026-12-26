"""Shared FastAPI dependencies (lazy DB session injection)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session_factory


async def get_db_session_dep(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a lazy AsyncSession respecting test-injected `app.state.session_factory`."""
    factory = getattr(request.app.state, "session_factory", None) or get_session_factory()
    async with factory() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db_session_dep)]
