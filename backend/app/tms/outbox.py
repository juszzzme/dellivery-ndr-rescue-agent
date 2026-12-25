"""Crash-safe idempotent TMS write outbox with read-before-retry reconciliation.

Guarantees:
1. Every TMS mutation computes a deterministic `Idempotency-Key` from
   `(tenant_hash, awb, ndr_id, action, [nonce], canonical_payload)`. Passing a
   per-confirmation-turn `nonce` (e.g., `conversation.version`) allows A->B->A
   slot changes across turns while still deduplicating retries of the same turn.
2. A `tms_write_intents` row is persisted and COMMITTED to Postgres *before* any
   outbound HTTP POST is sent, so crashes never lose write intent state.
3. Same-process concurrent submissions serialize via `_INFLIGHT_LOCKS`, while
   multi-worker deployments are protected by a 30s stale-`PENDING` lease guard
   and `claim_retryable_intents()` (`SELECT ... FOR UPDATE SKIP LOCKED`).
4. On timeout, connection drop, or HTTP 409, the intent is persisted as
   `UNKNOWN_OUTCOME` and reconciled via `GET /v1/shipments/{awb}` matching exact
   live payload fields (`date` AND `slot`; exact normalized `address.line1` +
   `pincode`) before ever retrying POST.
5. Zero raw PII (phone numbers, `address.line1`, secrets) is written to
   `reattempt.note`, `shipment_events.details`, `tms_response`, or `last_error`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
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
from app.tms.client import (
    ALLOWED_WRITE_ACTIONS,
    TMSAmbiguousOutcomeError,
    TMSClient,
    TMSClientError,
    TMSConflictError,
    TMSError,
    scrub_secrets,
)
from app.tms.rate_limiter import tenant_hash_for_key

logger = logging.getLogger(__name__)


class TMSWriteInFlightError(TMSError):
    """Another worker recently created this PENDING intent and is still within its lease window."""


class _KeyLockRegistry:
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


_INFLIGHT_LOCKS = _KeyLockRegistry()


@dataclass(frozen=True)
class OutboxResult:
    """Structured result of an outbox-backed TMS write execution."""

    intent_id: uuid.UUID
    idempotency_key: str
    status: str
    tms_response: dict[str, Any]
    reconciled: bool = False
    deduplicated: bool = False


def make_idempotency_key(
    tenant_hash: str,
    awb: str,
    ndr_id: str,
    action: str,
    payload: dict[str, Any],
    *,
    nonce: str | int = "",
) -> str:
    """Compute deterministic `dlv-<sha256[:32]>` Idempotency-Key from canonical JSON.

    Pass `nonce=conversation.version` (or confirmation-turn ID) so retries/double-clicks
    of the same confirmation turn share one key, while an A->B->A customer change on a
    later turn produces a fresh key that won't collide locally or in TMS's dedupe cache.
    """
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    nonce_str = str(nonce).strip()
    if nonce_str:
        raw = f"{tenant_hash}:{awb}:{ndr_id}:{action}:{nonce_str}:{canonical}".encode()
    else:
        raw = f"{tenant_hash}:{awb}:{ndr_id}:{action}:{canonical}".encode()
    digest = hashlib.sha256(raw).hexdigest()[:32]
    return f"dlv-{digest}"


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _sanitize_payload(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Return a clean copy of payload with secrets/phones scrubbed from `reattempt.note`."""
    clean = dict(payload)
    if action == "reattempt" and isinstance(clean.get("note"), str):
        clean["note"] = scrub_secrets(clean["note"])
    return clean


def _scrub_tms_response(value: Any) -> Any:
    """Defense-in-depth PII redaction before persisting `intent.tms_response` to Postgres."""
    if isinstance(value, dict):
        scrubbed: dict[str, Any] = {}
        for key, item in value.items():
            lower_key = str(key).lower()
            if lower_key == "phone":
                scrubbed[key] = "[PHONE_REDACTED]"
            elif lower_key == "address" and isinstance(item, dict):
                addr_copy = _scrub_tms_response(item)
                if "line1" in addr_copy and addr_copy["line1"]:
                    addr_copy["line1"] = "[REDACTED]"
                if "landmark" in addr_copy and addr_copy["landmark"]:
                    addr_copy["landmark"] = "[REDACTED]"
                scrubbed[key] = addr_copy
            else:
                scrubbed[key] = _scrub_tms_response(item)
        return scrubbed
    if isinstance(value, list):
        return [_scrub_tms_response(item) for item in value]
    if isinstance(value, str):
        return scrub_secrets(value)
    return value


def _safe_event_details(
    *,
    action: str,
    idempotency_key: str,
    intent_id: uuid.UUID,
    payload: dict[str, Any],
    attempts: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build PII-free metadata for `shipment_events.details` (never raw address/phone)."""
    details: dict[str, Any] = {
        "action": action,
        "idempotency_key": idempotency_key,
        "intent_id": str(intent_id),
        "attempts": attempts,
    }
    if action == "reattempt":
        details["date"] = payload.get("date")
        details["slot"] = payload.get("slot")
    elif action == "address":
        # Store only non-PII routing fields (pincode / city) — never raw line1 or landmark.
        details["pincode"] = payload.get("pincode")
        if payload.get("city"):
            details["city"] = payload.get("city")
    elif action == "payment-mode":
        details["mode"] = payload.get("mode")
    elif action == "rto":
        details["reason"] = scrub_secrets(str(payload.get("reason") or ""))[:120]

    if extra:
        details.update(extra)
    return details


def shipment_matches_payload(
    shipment: dict[str, Any],
    action: str,
    payload: dict[str, Any],
) -> bool:
    """Return True iff the live TMS shipment state proves this exact mutation committed.

    Checks authoritative live fields first (BOTH `date` AND `slot` for reattempt; exact
    normalized `pincode` AND `line1` for address) so stale append-only timeline entries
    from earlier updates never produce false-positive reconciliations.
    """
    timeline = shipment.get("timeline")
    timeline_entries = timeline if isinstance(timeline, list) else []

    if action == "reattempt":
        target_date = str(payload.get("date") or "").strip()
        target_slot = _norm_text(payload.get("slot"))
        if not target_date or not target_slot:
            return False

        next_attempt = shipment.get("next_attempt")
        if isinstance(next_attempt, dict):
            actual_date = str(next_attempt.get("date") or "").strip()
            actual_slot = _norm_text(next_attempt.get("slot"))
            return actual_date == target_date and actual_slot == target_slot

        # Fallback to timeline only when top-level next_attempt is absent.
        for entry in reversed(timeline_entries):
            if not isinstance(entry, dict):
                continue
            if str(entry.get("event") or "").upper() == "REATTEMPT_SCHEDULED":
                detail = _norm_text(entry.get("detail"))
                if target_date.lower() in detail and target_slot in detail:
                    return True
        return False

    if action == "address":
        target_pin = _norm_text(payload.get("pincode"))
        target_line1 = _norm_text(payload.get("line1"))
        if not target_pin or not target_line1:
            return False

        addr = shipment.get("address")
        if isinstance(addr, dict):
            # Authoritative live address: exact normalized match only (no substring or
            # timeline fall-through, preventing stale A->B->A false positives).
            actual_pin = _norm_text(addr.get("pincode"))
            actual_line1 = _norm_text(addr.get("line1"))
            return actual_pin == target_pin and actual_line1 == target_line1

        # Fallback to timeline only when top-level address dict is absent.
        for entry in reversed(timeline_entries):
            if not isinstance(entry, dict):
                continue
            if "ADDRESS" in str(entry.get("event") or "").upper():
                detail = _norm_text(entry.get("detail"))
                if detail == f"{target_pin} {target_line1}":
                    return True
        return False

    if action == "payment-mode":
        mode = str(shipment.get("payment_mode") or "").upper()
        if mode in {"PREPAID", "PREPAID_PENDING"} or bool(shipment.get("payment_link")):
            return True
        for entry in reversed(timeline_entries):
            if not isinstance(entry, dict):
                continue
            ev = str(entry.get("event") or "").upper()
            if "PREPAID" in ev or "PAYMENT" in ev:
                return True
        return False

    if action == "rto":
        status = str(shipment.get("status") or "").upper()
        if status in {"RTO", "RTO_CONFIRMED", "RTO_INITIATED"}:
            return True
        for entry in reversed(timeline_entries):
            if not isinstance(entry, dict):
                continue
            if "RTO" in str(entry.get("event") or "").upper():
                return True
        return False

    if action == "opt-out":
        if shipment.get("opted_out") is True:
            return True
        for entry in reversed(timeline_entries):
            if not isinstance(entry, dict):
                continue
            ev = str(entry.get("event") or "").upper()
            if "OPT_OUT" in ev or "OPT-OUT" in ev:
                return True
        return False

    return False


async def reconcile_via_shipment_get(
    tms_client: TMSClient,
    *,
    api_key: str,
    awb: str,
    action: str,
    payload: dict[str, Any],
    is_background: bool = False,
) -> tuple[bool, dict[str, Any]]:
    """Query `GET /v1/shipments/{awb}` and check if this exact mutation already committed."""
    shipment = await tms_client.get_shipment(api_key, awb, is_background=is_background)
    return shipment_matches_payload(shipment, action, payload), shipment


async def claim_retryable_intents(
    session: AsyncSession,
    *,
    stale_pending_seconds: float = 30.0,
    limit: int = 20,
) -> list[TMSWriteIntent]:
    """Claim `UNKNOWN_OUTCOME` and stale `PENDING` intents for `/internal/tick` retries.

    Uses `SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL so concurrent cron workers
    never claim the same outbox intent simultaneously (SQLite safely ignores the clause).
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=stale_pending_seconds)
    stmt = (
        select(TMSWriteIntent)
        .where(
            or_(
                TMSWriteIntent.status == "UNKNOWN_OUTCOME",
                and_(
                    TMSWriteIntent.status == "PENDING",
                    TMSWriteIntent.updated_at <= cutoff,
                ),
            )
        )
        .order_by(TMSWriteIntent.updated_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list((await session.execute(stmt)).scalars().all())


async def _find_or_create_intent(
    session: AsyncSession,
    *,
    idempotency_key: str,
    tenant_hash: str,
    awb: str,
    conversation_id: uuid.UUID | None,
    action: str,
    payload: dict[str, Any],
) -> tuple[TMSWriteIntent, bool]:
    """Fetch existing intent by `idempotency_key` or insert a new PENDING row safely."""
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
        # Another worker inserted the exact same idempotency_key concurrently.
        existing = (
            await session.execute(
                select(TMSWriteIntent).where(TMSWriteIntent.idempotency_key == idempotency_key)
            )
        ).scalar_one()
        return existing, False


def _record_event(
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
    """Execute a crash-safe, idempotent TMS mutation through the `tms_write_intents` outbox.

    Transaction contract:
        This function **commits `session`** as an explicit transaction boundary before and
        after external HTTP calls so no Postgres row lock is held across network I/O.
        Callers must use `expire_on_commit=False` (enforced by `get_session_factory()`).

    Execution sequence:
    1. Scrub `reattempt.note` and compute deterministic `Idempotency-Key` (with optional `nonce`).
    2. Serialize same-key concurrent callers in-process via `_INFLIGHT_LOCKS`.
    3. Insert `tms_write_intents(status='PENDING')` + `TMS_WRITE_PENDING` event and
       COMMIT to Postgres *before* any outbound HTTP call.
    4. Short-circuit immediately if already `COMMITTED` (0 duplicate HTTP calls) or
       `FAILED_PERMANENT`.
    5. If another worker inserted a fresh `PENDING` row (`< stale_pending_seconds` old),
       raise `TMSWriteInFlightError` instead of issuing a duplicate POST.
    6. If status is `UNKNOWN_OUTCOME`, reconcile via `GET /v1/shipments/{awb}` BEFORE POSTing.
    7. Send `POST /v1/shipments/{awb}/{action}` with `Idempotency-Key`.
    8. On timeout / dropped connection / 409: mark `UNKNOWN_OUTCOME` & COMMIT, then
       reconcile via `GET /v1/shipments/{awb}`. Only retry POST (with the SAME
       `Idempotency-Key`) if TMS confirms the payload is NOT present.
    9. On permanent 4xx (e.g. 422 SUNDAY): mark `FAILED_PERMANENT`, COMMIT, and raise.
    """
    if action not in ALLOWED_WRITE_ACTIONS:
        raise ValueError(
            f"Unsupported TMS action {action!r}; must be one of {sorted(ALLOWED_WRITE_ACTIONS)}"
        )

    clean_payload = _sanitize_payload(action, payload)
    tenant_hash = tenant_hash_for_key(api_key)
    idem_key = idempotency_key or make_idempotency_key(
        tenant_hash, awb, ndr_id, action, clean_payload, nonce=nonce
    )

    async with _INFLIGHT_LOCKS.acquire(idem_key):
        intent, created = await _find_or_create_intent(
            session,
            idempotency_key=idem_key,
            tenant_hash=tenant_hash,
            awb=awb,
            conversation_id=conversation_id,
            action=action,
            payload=clean_payload,
        )

        # Short-circuit: already committed by an earlier turn or concurrent caller.
        if intent.status == "COMMITTED":
            return OutboxResult(
                intent_id=intent.id,
                idempotency_key=intent.idempotency_key,
                status="COMMITTED",
                tms_response=dict(intent.tms_response or {}),
                reconciled=False,
                deduplicated=True,
            )

        # Short-circuit: permanent failure (e.g. 422 SUNDAY) for this exact payload+nonce.
        if intent.status == "FAILED_PERMANENT":
            raise TMSClientError(
                intent.last_error or f"Permanent TMS failure for {action}",
                status_code=intent.last_http_status,
            )

        # Multi-worker lease guard: do not duplicate an in-flight PENDING row owned by another
        # worker until its stale_pending_seconds lease has elapsed.
        if not created and intent.status == "PENDING" and intent.updated_at is not None:
            age_seconds = (datetime.now(UTC) - _as_utc(intent.updated_at)).total_seconds()
            if age_seconds < stale_pending_seconds:
                raise TMSWriteInFlightError(
                    f"TMS write {idem_key} is already PENDING on another worker "
                    f"({age_seconds:.1f}s < {stale_pending_seconds:.1f}s lease)"
                )

        if created:
            _record_event(
                session,
                tenant_hash=tenant_hash,
                awb=awb,
                conversation_id=conversation_id,
                event_type="TMS_WRITE_PENDING",
                actor=actor,
                details=_safe_event_details(
                    action=action,
                    idempotency_key=idem_key,
                    intent_id=intent.id,
                    payload=clean_payload,
                    attempts=1,
                ),
            )

        # Recovery-first: if a prior run left this intent UNKNOWN_OUTCOME, reconcile FIRST.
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
                scrubbed_snapshot = _scrub_tms_response(snapshot)
                intent.status = "COMMITTED"
                intent.last_http_status = 200
                intent.last_error = None
                intent.tms_response = scrubbed_snapshot
                intent.updated_at = datetime.now(UTC)
                _record_event(
                    session,
                    tenant_hash=tenant_hash,
                    awb=awb,
                    conversation_id=conversation_id,
                    event_type="TMS_RECONCILED",
                    actor="system",
                    details=_safe_event_details(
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
                    tms_response=scrubbed_snapshot,
                    reconciled=True,
                    deduplicated=False,
                )

        # Attempt POST, with read-before-retry reconciliation on ambiguous/409 outcomes.
        for retry_round in range(max_reconcile_retries + 1):
            intent.attempts += 1
            intent.updated_at = datetime.now(UTC)
            # CRASH-SAFETY INVARIANT: Commit PENDING intent & incremented attempts BEFORE HTTP.
            await session.commit()

            try:
                response = await tms_client.post_action(
                    api_key,
                    awb,
                    action,
                    clean_payload,
                    idem_key,
                    is_background=is_background,
                )
            except TMSClientError as exc:
                # Non-retryable 4xx (e.g. 422 SUNDAY, 404, 401)
                intent.status = "FAILED_PERMANENT"
                intent.last_http_status = exc.status_code
                intent.last_error = exc.safe_message
                intent.updated_at = datetime.now(UTC)
                _record_event(
                    session,
                    tenant_hash=tenant_hash,
                    awb=awb,
                    conversation_id=conversation_id,
                    event_type="TMS_WRITE_FAILED",
                    actor="system",
                    details=_safe_event_details(
                        action=action,
                        idempotency_key=idem_key,
                        intent_id=intent.id,
                        payload=clean_payload,
                        attempts=intent.attempts,
                        extra={
                            "http_status": exc.status_code,
                            "error_code": exc.error_code,
                        },
                    ),
                )
                await session.commit()
                raise
            except (TMSAmbiguousOutcomeError, TMSConflictError) as exc:
                # Step A: Persist UNKNOWN_OUTCOME immediately so a crash mid-reconcile is safe.
                intent.status = "UNKNOWN_OUTCOME"
                intent.last_http_status = exc.status_code
                intent.last_error = exc.safe_message
                intent.updated_at = datetime.now(UTC)
                await session.commit()

                # Step B: Reconcile via GET /v1/shipments/{awb} before deciding whether to retry.
                matched, snapshot = await reconcile_via_shipment_get(
                    tms_client,
                    api_key=api_key,
                    awb=awb,
                    action=action,
                    payload=clean_payload,
                    is_background=is_background,
                )
                if matched:
                    logger.info(
                        "Reconciled TMS write %s (%s) via GET /v1/shipments/%s; 0 duplicate POSTs",
                        idem_key,
                        action,
                        awb,
                    )
                    scrubbed_snapshot = _scrub_tms_response(snapshot)
                    intent.status = "COMMITTED"
                    intent.last_http_status = 200
                    intent.last_error = None
                    intent.tms_response = scrubbed_snapshot
                    intent.updated_at = datetime.now(UTC)
                    _record_event(
                        session,
                        tenant_hash=tenant_hash,
                        awb=awb,
                        conversation_id=conversation_id,
                        event_type="TMS_RECONCILED",
                        actor="system",
                        details=_safe_event_details(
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
                        tms_response=scrubbed_snapshot,
                        reconciled=True,
                        deduplicated=False,
                    )

                # Not present in TMS -> safe to retry with the SAME Idempotency-Key if budget left.
                if retry_round < max_reconcile_retries:
                    logger.warning(
                        "TMS write %s (%s) absent on %s after %s; retrying with same key",
                        idem_key,
                        action,
                        awb,
                        type(exc).__name__,
                    )
                    continue
                raise

            # HTTP 200 OK -> mark COMMITTED and log timeline event.
            scrubbed_response = _scrub_tms_response(response)
            intent.status = "COMMITTED"
            intent.last_http_status = 200
            intent.last_error = None
            intent.tms_response = scrubbed_response
            intent.updated_at = datetime.now(UTC)
            _record_event(
                session,
                tenant_hash=tenant_hash,
                awb=awb,
                conversation_id=conversation_id,
                event_type="TMS_WRITE_COMMITTED",
                actor=actor,
                details=_safe_event_details(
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
                tms_response=scrubbed_response,
                reconciled=False,
                deduplicated=False,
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
        ndr_id="",  # Existing intent is looked up directly via its persisted idempotency_key.
        action=intent.action,
        payload=dict(intent.payload),
        conversation_id=intent.conversation_id,
        actor="system",
        is_background=is_background,
        stale_pending_seconds=stale_pending_seconds,
        idempotency_key=intent.idempotency_key,
    )
