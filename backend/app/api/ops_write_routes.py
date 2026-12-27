"""Human Ops Desk mutation routes with `is_eval=True` read-only wall & Postgres FOR UPDATE locks."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import Orchestrator
from app.agent.orchestrator_types import utc_now
from app.api.deps import DbSession
from app.api.schemas import (
    AgentMessageRequest,
    ConversationSummaryOut,
    MessageOut,
    OverrideRequest,
    SyncNowResponse,
)
from app.api.security import rate_limit_dependency
from app.db.models import Conversation, Message, ShipmentEvent
from app.safety.pii import scrub_text_pii
from app.tms.client import TMSClient, TMSClientError, TMSError
from app.tms.outbox import execute_tms_write

_TERMINAL_STATUSES = frozenset({"resolved", "rto_confirmed", "opted_out"})
_ACTION_TO_OUTCOME = {
    "reattempt": "reattempt",
    "address": "address_update",
    "payment-mode": "prepaid",
    "rto": "rto",
}


def get_default_tms_key(request: Request) -> str:
    key = request.app.state.settings.tms_api_key.get_secret_value().strip()
    if not key:
        raise HTTPException(status_code=503, detail="Default TMS API key not configured")
    return key


async def load_mutable_conversation(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    *,
    lock: bool = True,
) -> Conversation:
    """Load conversation with Postgres FOR UPDATE and enforce the `is_eval=True` read-only wall."""
    stmt = select(Conversation).where(Conversation.id == conversation_id)
    bind = session.get_bind()
    if lock and bind is not None and bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    conv = (await session.execute(stmt)).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conv.is_eval:
        raise HTTPException(
            status_code=403,
            detail="Eval conversations are read-only in Ops Console",
        )
    return conv


ops_write_router = APIRouter(prefix="/api", tags=["ops-write"])


@ops_write_router.post(
    "/conversations/{conversation_id}/takeover",
    response_model=ConversationSummaryOut,
    dependencies=[Depends(rate_limit_dependency("ops"))],
)
async def takeover_conversation(
    conversation_id: uuid.UUID,
    session: DbSession,
) -> ConversationSummaryOut:
    """Atomically switch conversation ownership to human Ops agent."""
    conv = await load_mutable_conversation(session, conversation_id, lock=True)
    prev_owner = conv.owner
    conv.owner = "human"
    conv.updated_at = utc_now()
    session.add(
        ShipmentEvent(
            tenant_hash=conv.tenant_hash,
            awb=conv.awb,
            conversation_id=conv.id,
            event_type="HUMAN_TAKEOVER",
            actor="human_agent",
            details={"previous_owner": prev_owner},
        )
    )
    await session.commit()
    await session.refresh(conv)
    return ConversationSummaryOut.model_validate(conv)


@ops_write_router.post(
    "/conversations/{conversation_id}/handback",
    response_model=ConversationSummaryOut,
    dependencies=[Depends(rate_limit_dependency("ops"))],
)
async def handback_conversation(
    conversation_id: uuid.UUID,
    session: DbSession,
) -> ConversationSummaryOut:
    """Hand conversation back to bot; resets `escalated` -> `open`/`OPEN_NDR` (never terminal)."""
    conv = await load_mutable_conversation(session, conversation_id, lock=True)
    conv.owner = "bot"
    reset_from_escalated = False
    if conv.status not in _TERMINAL_STATUSES and (
        conv.status == "escalated" or conv.fsm_state == "ESCALATED_HUMAN"
    ):
        conv.status = "open"
        conv.fsm_state = "OPEN_NDR"
        conv.pending_action = {}
        reset_from_escalated = True
    conv.updated_at = utc_now()
    session.add(
        ShipmentEvent(
            tenant_hash=conv.tenant_hash,
            awb=conv.awb,
            conversation_id=conv.id,
            event_type="HUMAN_HANDBACK",
            actor="human_agent",
            details={
                "reset_from_escalated": reset_from_escalated,
                "status": conv.status,
                "fsm_state": conv.fsm_state,
            },
        )
    )
    await session.commit()
    await session.refresh(conv)
    return ConversationSummaryOut.model_validate(conv)


@ops_write_router.post(
    "/conversations/{conversation_id}/agent-message",
    response_model=MessageOut,
    dependencies=[Depends(rate_limit_dependency("ops"))],
)
async def post_agent_message(
    conversation_id: uuid.UUID,
    req: AgentMessageRequest,
    session: DbSession,
) -> MessageOut:
    """Send a manual Ops agent message (requires `owner == 'human'`, scrubs PII)."""
    conv = await load_mutable_conversation(session, conversation_id, lock=True)
    if conv.owner != "human":
        raise HTTPException(
            status_code=409,
            detail="Take over conversation before sending human agent messages",
        )
    scrubbed = scrub_text_pii(req.text)
    now_utc = utc_now()
    msg = Message(
        conversation_id=conv.id,
        sender="human_agent",
        text=scrubbed,
        detected_language=conv.active_language,
        msg_metadata={"source": "human_agent"},
    )
    session.add(msg)
    conv.updated_at = now_utc
    session.add(
        ShipmentEvent(
            tenant_hash=conv.tenant_hash,
            awb=conv.awb,
            conversation_id=conv.id,
            event_type="HUMAN_MESSAGE_SENT",
            actor="human_agent",
            details={"chars": len(scrubbed)},
        )
    )
    await session.commit()
    await session.refresh(msg)
    return MessageOut.model_validate(msg)


@ops_write_router.post(
    "/conversations/{conversation_id}/override",
    dependencies=[Depends(rate_limit_dependency("ops"))],
)
async def manual_override(
    conversation_id: uuid.UUID,
    req: OverrideRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    """Commit manual Ops TMS action through crash-safe outbox (allowed on opted_out; 0 msgs!)."""
    conv = await load_mutable_conversation(session, conversation_id, lock=True)
    api_key = get_default_tms_key(request)
    tms_client: TMSClient = request.app.state.tms_client
    conv.version += 1

    try:
        outbox_res = await execute_tms_write(
            session,
            tms_client,
            api_key=api_key,
            awb=conv.awb,
            ndr_id=conv.ndr_id,
            action=req.action,
            payload=req.payload,
            conversation_id=conv.id,
            actor="human_agent",
            nonce=conv.version,
        )
    except TMSClientError as exc:
        raise HTTPException(status_code=exc.status_code or 422, detail=exc.safe_message) from exc
    except TMSError as exc:
        raise HTTPException(status_code=502, detail="Upstream TMS override failed") from exc

    now_utc = utc_now()
    conv.outcome_action = _ACTION_TO_OUTCOME[req.action]
    conv.pending_action = {}
    conv.resolved_at = conv.resolved_at or now_utc
    conv.updated_at = now_utc
    if conv.status != "opted_out":
        conv.status = "rto_confirmed" if req.action == "rto" else "resolved"
        conv.fsm_state = "RTO_CONFIRMED" if req.action == "rto" else "RESOLVED"
    await session.commit()
    await session.refresh(conv)

    return {
        "conversation": ConversationSummaryOut.model_validate(conv).model_dump(mode="json"),
        "idempotency_key": outbox_res.idempotency_key,
        "reconciled": outbox_res.reconciled,
        "status": outbox_res.status,
    }


@ops_write_router.post(
    "/sync-now",
    response_model=SyncNowResponse,
    dependencies=[Depends(rate_limit_dependency("ops"))],
)
async def sync_now(request: Request, session: DbSession) -> SyncNowResponse:
    """Run one bounded open-NDR poll for the default demo tenant."""
    api_key = get_default_tms_key(request)
    tms_client: TMSClient = request.app.state.tms_client
    orchestrator: Orchestrator = request.app.state.orchestrator

    try:
        ndrs = await tms_client.list_open_ndrs(
            api_key, status="open", is_background=False, max_pages=2
        )
    except TMSError as exc:
        raise HTTPException(status_code=502, detail="TMS sync failed") from exc

    started, skipped = 0, 0
    for ndr_event in ndrs:
        if (
            not isinstance(ndr_event, dict)
            or not ndr_event.get("awb")
            or not ndr_event.get("ndr_id")
        ):
            skipped += 1
            continue
        res = await orchestrator.start_conversation(
            session, api_key=api_key, ndr_event=ndr_event, is_eval=False
        )
        if res.already_existed:
            skipped += 1
        else:
            started += 1
    return SyncNowResponse(polled=len(ndrs), started=started, skipped=skipped)
