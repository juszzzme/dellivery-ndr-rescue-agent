"""Crash-safe idempotent TMS write outbox with read-before-retry reconciliation."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TMSWriteIntent
from app.tms.client import (
    ALLOWED_WRITE_ACTIONS,
    TMSAmbiguousOutcomeError,
    TMSClient,
    TMSClientError,
    TMSConflictError,
)
from app.tms.outbox_reconcile import (
    make_idempotency_key,
    reconcile_via_shipment_get,
    safe_event_details,
    sanitize_payload,
    shipment_matches_payload,
)
from app.tms.outbox_store import (
    KeyLockRegistry,
    OutboxResult,
    TMSWriteInFlightError,
    as_utc,
    claim_retryable_intents,
    commit_intent_success,
    find_or_create_intent,
    record_outbox_event,
)
from app.tms.rate_limiter import tenant_hash_for_key

logger = logging.getLogger(__name__)
_INFLIGHT_LOCKS = KeyLockRegistry()

__all__ = [
    "OutboxResult",
    "TMSWriteInFlightError",
    "claim_retryable_intents",
    "execute_tms_write",
    "make_idempotency_key",
    "reconcile_via_shipment_get",
    "retry_write_intent",
    "shipment_matches_payload",
]


async def execute_tms_write(
    session: AsyncSession,
    tms_client: TMSClient,
    *,
    api_key: str,
    awb: str,
    ndr_id: str,
    action: str,
    payload: dict[str, Any],
    conversation_id: uuid.UUID | None = None,
    actor: str = "bot",
    is_background: bool = False,
    max_reconcile_retries: int = 1,
    nonce: str | int = "",
    stale_pending_seconds: float = 30.0,
    idempotency_key: str | None = None,
) -> OutboxResult:
    """Execute a crash-safe, idempotent TMS mutation through `tms_write_intents`."""
    if action not in ALLOWED_WRITE_ACTIONS:
        raise ValueError(
            f"Unsupported TMS action {action!r}; must be one of {sorted(ALLOWED_WRITE_ACTIONS)}"
        )

    clean_payload = sanitize_payload(action, payload)
    tenant_hash = tenant_hash_for_key(api_key)
    idem_key = idempotency_key or make_idempotency_key(
        tenant_hash, awb, ndr_id, action, clean_payload, nonce=nonce
    )

    async with _INFLIGHT_LOCKS.acquire(idem_key):
        intent, created = await find_or_create_intent(
            session,
            idempotency_key=idem_key,
            tenant_hash=tenant_hash,
            awb=awb,
            conversation_id=conversation_id,
            action=action,
            payload=clean_payload,
        )
        if intent.status == "COMMITTED":
            return OutboxResult(
                intent_id=intent.id,
                idempotency_key=intent.idempotency_key,
                status="COMMITTED",
                tms_response=dict(intent.tms_response or {}),
                deduplicated=True,
            )
        if intent.status == "FAILED_PERMANENT":
            raise TMSClientError(
                intent.last_error or f"Permanent TMS failure for {action}",
                status_code=intent.last_http_status,
            )
        if not created and intent.status == "PENDING" and intent.updated_at is not None:
            age_seconds = (datetime.now(UTC) - as_utc(intent.updated_at)).total_seconds()
            if age_seconds < stale_pending_seconds:
                raise TMSWriteInFlightError(
                    f"TMS write {idem_key} is already PENDING on another worker "
                    f"({age_seconds:.1f}s < {stale_pending_seconds:.1f}s lease)"
                )

        if created:
            record_outbox_event(
                session,
                tenant_hash=tenant_hash,
                awb=awb,
                conversation_id=conversation_id,
                event_type="TMS_WRITE_PENDING",
                actor=actor,
                details=safe_event_details(
                    action=action,
                    idempotency_key=idem_key,
                    intent_id=intent.id,
                    payload=clean_payload,
                    attempts=1,
                ),
            )

        if intent.status == "UNKNOWN_OUTCOME":
            matched, snapshot = await reconcile_via_shipment_get(
                tms_client,
                api_key=api_key,
                awb=awb,
                action=action,
                payload=clean_payload,
                is_background=is_background,
            )
            if matched:
                return await commit_intent_success(
                    session,
                    intent=intent,
                    tenant_hash=tenant_hash,
                    awb=awb,
                    conversation_id=conversation_id,
                    action=action,
                    idem_key=idem_key,
                    clean_payload=clean_payload,
                    raw_response=snapshot,
                    reconciled=True,
                    actor=actor,
                )

        for retry_round in range(max_reconcile_retries + 1):
            intent.attempts += 1
            intent.updated_at = datetime.now(UTC)
            await session.commit()  # Crash-safety invariant: commit BEFORE HTTP POST.

            try:
                response = await tms_client.post_action(
                    api_key, awb, action, clean_payload, idem_key, is_background=is_background
                )
            except TMSClientError as exc:
                intent.status = "FAILED_PERMANENT"
                intent.last_http_status = exc.status_code
                intent.last_error = exc.safe_message
                intent.updated_at = datetime.now(UTC)
                record_outbox_event(
                    session,
                    tenant_hash=tenant_hash,
                    awb=awb,
                    conversation_id=conversation_id,
                    event_type="TMS_WRITE_FAILED",
                    actor="system",
                    details=safe_event_details(
                        action=action,
                        idempotency_key=idem_key,
                        intent_id=intent.id,
                        payload=clean_payload,
                        attempts=intent.attempts,
                        extra={"http_status": exc.status_code, "error_code": exc.error_code},
                    ),
                )
                await session.commit()
                raise
            except (TMSAmbiguousOutcomeError, TMSConflictError) as exc:
                intent.status = "UNKNOWN_OUTCOME"
                intent.last_http_status = exc.status_code
                intent.last_error = exc.safe_message
                intent.updated_at = datetime.now(UTC)
                await session.commit()

                matched, snapshot = await reconcile_via_shipment_get(
                    tms_client,
                    api_key=api_key,
                    awb=awb,
                    action=action,
                    payload=clean_payload,
                    is_background=is_background,
                )
                if matched:
                    logger.info("Reconciled TMS write %s (%s) on %s", idem_key, action, awb)
                    return await commit_intent_success(
                        session,
                        intent=intent,
                        tenant_hash=tenant_hash,
                        awb=awb,
                        conversation_id=conversation_id,
                        action=action,
                        idem_key=idem_key,
                        clean_payload=clean_payload,
                        raw_response=snapshot,
                        reconciled=True,
                        actor=actor,
                    )
                if retry_round < max_reconcile_retries:
                    continue
                raise

            return await commit_intent_success(
                session,
                intent=intent,
                tenant_hash=tenant_hash,
                awb=awb,
                conversation_id=conversation_id,
                action=action,
                idem_key=idem_key,
                clean_payload=clean_payload,
                raw_response=response,
                reconciled=False,
                actor=actor,
            )

        raise AssertionError("unreachable")  # pragma: no cover


async def retry_write_intent(
    session: AsyncSession,
    tms_client: TMSClient,
    *,
    intent: TMSWriteIntent,
    api_key: str,
    is_background: bool = True,
    stale_pending_seconds: float = 30.0,
) -> OutboxResult:
    """Retry a persisted `PENDING` (stale) or `UNKNOWN_OUTCOME` intent (for /internal/tick)."""
    return await execute_tms_write(
        session,
        tms_client,
        api_key=api_key,
        awb=intent.awb,
        ndr_id="",
        action=intent.action,
        payload=dict(intent.payload),
        conversation_id=intent.conversation_id,
        actor="system",
        is_background=is_background,
        stale_pending_seconds=stale_pending_seconds,
        idempotency_key=intent.idempotency_key,
    )
