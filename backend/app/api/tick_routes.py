"""Neon-safe periodic cron endpoint (`POST /internal/tick`) executing 4 bounded maintenance jobs."""

from __future__ import annotations

import hmac
import logging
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
_REMINDER_BATCH_LIMIT = 25
_OUTBOX_BATCH_LIMIT = 20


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
) -> tuple[int, int]:
    """Job 1: Poll open NDRs for default tenant (20 RPM background cap) and start unseen chats."""
    if not default_api_key:
        return 0, 0
    try:
        ndrs = await tms_client.list_open_ndrs(
            default_api_key, status="open", is_background=True, max_pages=2
        )
    except TMSError as exc:
        logger.warning("Tick NDR poll failed: %s", scrub_error_text(str(exc)))
        return 0, 0

    ingested = 0
    for ndr_event in ndrs:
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
    return len(ndrs), ingested


async def _dispatch_due_reminders(
    session: AsyncSession,
    *,
    orchestrator: Orchestrator,
    now_utc: datetime,
) -> int:
    """Job 2: Send <=1 due reminder or escalate (strictly skips `is_eval=True` and `opt_outs`)."""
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
    for conv_id in due_ids:
        res = await orchestrator.send_reminder_or_escalate(session, conversation_id=conv_id)
        if res.action in ("reminder_sent", "escalated"):
            processed += 1
    return processed


async def _retry_stale_outbox(
    session: AsyncSession,
    *,
    tms_client: TMSClient,
    default_api_key: str,
) -> int:
    """Job 3: Retry stale PENDING / UNKNOWN_OUTCOME intents for the default tenant."""
    if not default_api_key:
        return 0
    default_tenant = tenant_hash_for_key(default_api_key)
    intents = await claim_retryable_intents(session, limit=_OUTBOX_BATCH_LIMIT)
    retried = 0
    for intent in intents:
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
    return retried


async def _purge_expired_eval_keys(session: AsyncSession, *, now_utc: datetime) -> int:
    """Job 4: Purge expired Fernet eval keys past their 2-hour TTL."""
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
    """Run all 4 bounded maintenance jobs in a single short wake-up window."""
    settings: Settings = request.app.state.settings
    tms_client: TMSClient = request.app.state.tms_client
    orchestrator: Orchestrator = request.app.state.orchestrator
    default_api_key = settings.tms_api_key.get_secret_value().strip()
    now_utc = utc_now()

    polled_ndrs, ingested = await _poll_default_tenant_ndrs(
        session,
        tms_client=tms_client,
        orchestrator=orchestrator,
        default_api_key=default_api_key,
    )
    reminders_processed = await _dispatch_due_reminders(
        session,
        orchestrator=orchestrator,
        now_utc=now_utc,
    )
    outbox_retried = await _retry_stale_outbox(
        session,
        tms_client=tms_client,
        default_api_key=default_api_key,
    )
    eval_keys_purged = await _purge_expired_eval_keys(session, now_utc=now_utc)

    return TickSummaryOut(
        polled_ndrs=polled_ndrs,
        ingested=ingested,
        reminders_processed=reminders_processed,
        outbox_retried=outbox_retried,
        eval_keys_purged=eval_keys_purged,
    )
