"""Database & concurrency helpers for the crash-safe TMS write outbox."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ShipmentEvent, TMSWriteIntent
from app.tms.errors import TMSError
from app.tms.outbox_reconcile import safe_event_details, scrub_tms_response


class TMSWriteInFlightError(TMSError):
    """Another worker recently created this PENDING intent and is still within its lease window."""


class KeyLockRegistry:
    """Ref-counted per-key asyncio.Lock registry (zero memory leak across keys/tests)."""

    def __init__(self) -> None:
        self._locks: dict[str, tuple[asyncio.Lock, int]] = {}

    @asynccontextmanager
    async def acquire(self, key: str) -> AsyncIterator[None]:
        lock, waiters = self._locks.get(key, (asyncio.Lock(), 0))
        self._locks[key] = (lock, waiters + 1)
        try:
            async with lock:
                yield
        finally:
            cur_lock, cur_waiters = self._locks[key]
            if cur_waiters <= 1:
                self._locks.pop(key, None)
            else:
                self._locks[key] = (cur_lock, cur_waiters - 1)


@dataclass(frozen=True)
class OutboxResult:
    """Structured result of an outbox-backed TMS write execution."""

    intent_id: uuid.UUID
    idempotency_key: str
    status: str
    tms_response: dict[str, Any]
    reconciled: bool = False
    deduplicated: bool = False


def as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


async def claim_retryable_intents(
    session: AsyncSession,
    *,
    stale_pending_seconds: float = 30.0,
    limit: int = 20,
) -> list[TMSWriteIntent]:
    """Claim `UNKNOWN_OUTCOME` and stale `PENDING` intents for `/internal/tick` retries."""
    cutoff = datetime.now(UTC) - timedelta(seconds=stale_pending_seconds)
    stmt = (
        select(TMSWriteIntent)
        .where(
            or_(
                TMSWriteIntent.status == "UNKNOWN_OUTCOME",
                and_(TMSWriteIntent.status == "PENDING", TMSWriteIntent.updated_at <= cutoff),
            )
        )
        .order_by(TMSWriteIntent.updated_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list((await session.execute(stmt)).scalars().all())


async def find_or_create_intent(
    session: AsyncSession,
    *,
    idempotency_key: str,
    tenant_hash: str,
    awb: str,
    conversation_id: uuid.UUID | None,
    action: str,
    payload: dict[str, Any],
) -> tuple[TMSWriteIntent, bool]:
    existing = (
        await session.execute(
            select(TMSWriteIntent).where(TMSWriteIntent.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    intent = TMSWriteIntent(
        id=uuid.uuid4(),
        idempotency_key=idempotency_key,
        tenant_hash=tenant_hash,
        awb=awb,
        conversation_id=conversation_id,
        action=action,
        payload=dict(payload),
        status="PENDING",
        attempts=0,
    )
    try:
        async with session.begin_nested():
            session.add(intent)
            await session.flush()
        return intent, True
    except IntegrityError:
        existing = (
            await session.execute(
                select(TMSWriteIntent).where(TMSWriteIntent.idempotency_key == idempotency_key)
            )
        ).scalar_one()
        return existing, False


def record_outbox_event(
    session: AsyncSession,
    *,
    tenant_hash: str,
    awb: str,
    conversation_id: uuid.UUID | None,
    event_type: str,
    actor: str,
    details: dict[str, Any],
) -> None:
    session.add(
        ShipmentEvent(
            tenant_hash=tenant_hash,
            awb=awb,
            conversation_id=conversation_id,
            event_type=event_type,
            actor=actor,
            details=details,
        )
    )


async def commit_intent_success(
    session: AsyncSession,
    *,
    intent: TMSWriteIntent,
    tenant_hash: str,
    awb: str,
    conversation_id: uuid.UUID | None,
    action: str,
    idem_key: str,
    clean_payload: dict[str, Any],
    raw_response: dict[str, Any],
    reconciled: bool,
    actor: str,
) -> OutboxResult:
    scrubbed = scrub_tms_response(raw_response)
    intent.status = "COMMITTED"
    intent.last_http_status = 200
    intent.last_error = None
    intent.tms_response = scrubbed
    intent.updated_at = datetime.now(UTC)
    record_outbox_event(
        session,
        tenant_hash=tenant_hash,
        awb=awb,
        conversation_id=conversation_id,
        event_type="TMS_RECONCILED" if reconciled else "TMS_WRITE_COMMITTED",
        actor="system" if reconciled else actor,
        details=safe_event_details(
            action=action,
            idempotency_key=idem_key,
            intent_id=intent.id,
            payload=clean_payload,
            attempts=intent.attempts,
        ),
    )
    await session.commit()
    return OutboxResult(
        intent_id=intent.id,
        idempotency_key=intent.idempotency_key,
        status="COMMITTED",
        tms_response=scrubbed,
        reconciled=reconciled,
        deduplicated=False,
    )
