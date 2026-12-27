"""Neon-safe periodic cron endpoint (`POST /internal/tick`) executing 4 bounded maintenance jobs."""

from __future__ import annotations

import hmac
import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import Orchestrator
from app.agent.orchestrator_types import utc_now
from app.api.deps import DbSession
from app.api.schemas import TickSummaryOut
from app.api.security import scrub_error_text
from app.config import Settings
from app.db.models import Conversation, OptOut
from app.tms.client import TMSClient, TMSError
from app.tms.outbox import TMSWriteInFlightError, claim_retryable_intents, retry_write_intent
from app.tms.rate_limiter import tenant_hash_for_key

logger = logging.getLogger(__name__)

_REMINDER_DELAY = timedelta(hours=2)
_REMINDER_BATCH_LIMIT = 10
_OUTBOX_BATCH_LIMIT = 10
_TICK_BUDGET_SECONDS = 25.0


def _require_tick_auth(request: Request) -> None:
    """Verify constant-time `Authorization: Bearer <INTERNAL_TICK_SECRET>`; fail-closed in prod."""
    settings: Settings = request.app.state.settings
    expected = settings.internal_tick_secret.get_secret_value().strip()
    if not expected:
        if settings.environment.lower() == "production":
            raise HTTPException(status_code=503, detail="Internal tick secret not configured")
        raise HTTPException(status_code=401, detail="Internal tick secret not configured")

    auth = request.headers.get("authorization", "")
    scheme, _, token = auth.partition(" ")
    if (
        scheme.lower() != "bearer"
        or not token.strip()
        or not hmac.compare_digest(token.strip(), expected)
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")


tick_router = APIRouter(tags=["internal"])


async def _poll_default_tenant_ndrs(
    session: AsyncSession,
    *,
    tms_client: TMSClient,
    orchestrator: Orchestrator,
    default_api_key: str,
    clock: Callable[[], float],
    deadline: float,
) -> tuple[int, int, bool]:
    """Job 4: Poll open NDRs for default tenant (20 RPM background cap) within wall-clock budget."""
    if not default_api_key or clock() >= deadline:
        return 0, 0, clock() >= deadline
    try:
        ndrs = await tms_client.list_open_ndrs(
            default_api_key, status="open", is_background=True, max_pages=2
        )
    except TMSError as exc:
        logger.warning("Tick NDR poll failed: %s", scrub_error_text(str(exc)))
        return 0, 0, False

    ingested = 0
    timed_out = False
    for ndr_event in ndrs:
        if clock() >= deadline:
            timed_out = True
            break
        if (
            not isinstance(ndr_event, dict)
            or not ndr_event.get("awb")
            or not ndr_event.get("ndr_id")
        ):
            continue
        start_res = await orchestrator.start_conversation(
            session,
            api_key=default_api_key,
            ndr_event=ndr_event,
            is_eval=False,
        )
        if not start_res.already_existed:
            ingested += 1
    return len(ndrs), ingested, timed_out


async def _dispatch_due_reminders(
    session: AsyncSession,
    *,
    orchestrator: Orchestrator,
    now_utc: datetime,
    clock: Callable[[], float],
    deadline: float,
) -> tuple[int, bool]:
    """Job 2: Send <=1 due reminder or escalate (strictly skips `is_eval=True` and `opt_outs`)."""
    if clock() >= deadline:
        return 0, True
    cutoff = now_utc - _REMINDER_DELAY
    opted_out_subq = exists(
        select(OptOut.id).where(
            OptOut.tenant_hash == Conversation.tenant_hash,
            or_(
                OptOut.awb == Conversation.awb,
                OptOut.phone_hash == Conversation.phone_hash,
            ),
        )
    )
    due_ids = (
        (
            await session.execute(
                select(Conversation.id)
                .where(
                    Conversation.status == "open",
                    Conversation.owner == "bot",
                    Conversation.is_eval.is_(False),
                    Conversation.last_customer_at.is_(None),
                    Conversation.last_bot_at.is_not(None),
                    Conversation.last_bot_at <= cutoff,
                    ~opted_out_subq,
                )
                .order_by(Conversation.last_bot_at.asc())
                .limit(_REMINDER_BATCH_LIMIT)
            )
        )
        .scalars()
        .all()
    )

    processed = 0
    timed_out = False
    for conv_id in due_ids:
        if clock() >= deadline:
            timed_out = True
            break
        res = await orchestrator.send_reminder_or_escalate(session, conversation_id=conv_id)
        if res.action in ("reminder_sent", "escalated"):
            processed += 1
    return processed, timed_out


async def _retry_stale_outbox(
    session: AsyncSession,
    *,
    tms_client: TMSClient,
    default_api_key: str,
    clock: Callable[[], float],
    deadline: float,
) -> tuple[int, bool]:
    """Job 3: Retry stale PENDING / UNKNOWN_OUTCOME intents within wall-clock budget."""
    if not default_api_key or clock() >= deadline:
        return 0, bool(default_api_key and clock() >= deadline)
    default_tenant = tenant_hash_for_key(default_api_key)
    intents = await claim_retryable_intents(session, limit=_OUTBOX_BATCH_LIMIT)
    retried = 0
    timed_out = False
    for intent in intents:
        if clock() >= deadline:
            timed_out = True
            break
        if intent.tenant_hash != default_tenant:
            continue
        try:
            res = await retry_write_intent(
                session,
                tms_client,
                intent=intent,
                api_key=default_api_key,
                is_background=True,
            )
            if res.status == "COMMITTED":
                retried += 1
        except (TMSError, TMSWriteInFlightError) as exc:
            logger.warning(
                "Tick outbox retry deferred for %s: %s",
                intent.idempotency_key,
                scrub_error_text(str(exc)),
            )
    return retried, timed_out


async def _purge_expired_eval_keys(session: AsyncSession, *, now_utc: datetime) -> int:
    """Job 1: Purge expired Fernet eval keys past their 2-hour TTL."""
    result = await session.execute(
        update(Conversation)
        .where(
            Conversation.encrypted_eval_key.is_not(None),
            Conversation.eval_key_expires_at.is_not(None),
            Conversation.eval_key_expires_at < now_utc,
        )
        .values(encrypted_eval_key=None, eval_key_expires_at=None)
    )
    await session.commit()
    return int(result.rowcount or 0)


@tick_router.post(
    "/internal/tick",
    response_model=TickSummaryOut,
    dependencies=[Depends(_require_tick_auth)],
)
async def run_internal_tick(
    request: Request,
    session: DbSession,
) -> TickSummaryOut:
    """Run all 4 bounded maintenance jobs (fast DB jobs first) inside a 25s wall-clock budget."""
    settings: Settings = request.app.state.settings
    tms_client: TMSClient = request.app.state.tms_client
    orchestrator: Orchestrator = request.app.state.orchestrator
    default_api_key = settings.tms_api_key.get_secret_value().strip()
    now_utc = utc_now()

    clock: Callable[[], float] = getattr(request.app.state, "tick_clock", time.monotonic)
    budget_s: float = float(getattr(request.app.state, "tick_budget_seconds", _TICK_BUDGET_SECONDS))
    tick_start = clock()
    deadline = tick_start + budget_s
    timings_ms: dict[str, int] = {}

    # 1. Fast DB-only: purge expired eval keys
    t0 = clock()
    eval_keys_purged = await _purge_expired_eval_keys(session, now_utc=now_utc)
    timings_ms["purge_eval_keys"] = int(max(0.0, clock() - t0) * 1000)

    # 2. Fast DB-only: dispatch due reminders/escalations
    t0 = clock()
    reminders_processed, rem_timeout = await _dispatch_due_reminders(
        session,
        orchestrator=orchestrator,
        now_utc=now_utc,
        clock=clock,
        deadline=deadline,
    )
    timings_ms["reminders"] = int(max(0.0, clock() - t0) * 1000)

    # 3. TMS-bound: retry stale outbox intents
    t0 = clock()
    outbox_retried, outbox_timeout = await _retry_stale_outbox(
        session,
        tms_client=tms_client,
        default_api_key=default_api_key,
        clock=clock,
        deadline=deadline,
    )
    timings_ms["outbox_retry"] = int(max(0.0, clock() - t0) * 1000)

    # 4. TMS-bound: poll open NDRs & ingest unseen chats
    t0 = clock()
    polled_ndrs, ingested, poll_timeout = await _poll_default_tenant_ndrs(
        session,
        tms_client=tms_client,
        orchestrator=orchestrator,
        default_api_key=default_api_key,
        clock=clock,
        deadline=deadline,
    )
    timings_ms["poll_ndrs"] = int(max(0.0, clock() - t0) * 1000)

    elapsed_ms = int(max(0.0, clock() - tick_start) * 1000)
    timed_out = rem_timeout or outbox_timeout or poll_timeout
    logger.info(
        "Tick completed: polled=%d ingested=%d reminders=%d outbox=%d purged=%d "
        "elapsed_ms=%d timed_out=%s timings=%s",
        polled_ndrs,
        ingested,
        reminders_processed,
        outbox_retried,
        eval_keys_purged,
        elapsed_ms,
        timed_out,
        timings_ms,
    )

    return TickSummaryOut(
        polled_ndrs=polled_ndrs,
        ingested=ingested,
        reminders_processed=reminders_processed,
        outbox_retried=outbox_retried,
        eval_keys_purged=eval_keys_purged,
        elapsed_ms=elapsed_ms,
        timed_out=timed_out,
        job_timings_ms=timings_ms,
    )
