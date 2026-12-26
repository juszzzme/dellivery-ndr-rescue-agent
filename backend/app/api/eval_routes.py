"""Automated evaluator parity hooks (`/api/eval/*`) with Fernet key custody & sync write-back."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from app.agent.orchestrator import Orchestrator
from app.agent.orchestrator_types import utc_now
from app.api.deps import DbSession
from app.api.schemas import (
    EvalMessageItem,
    EvalMessageRequest,
    EvalMessageResponse,
    EvalStartRequest,
    EvalStartResponse,
)
from app.api.security import decrypt_eval_key, encrypt_eval_key, rate_limit_dependency
from app.config import Settings
from app.db.models import Conversation
from app.safety.guards import is_opt_out
from app.tms.client import TMSClient, TMSClientError, TMSError
from app.tms.outbox_store import as_utc

_EVAL_KEY_TTL = timedelta(hours=2)
_GRACE_STATUSES = frozenset({"resolved", "rto_confirmed", "escalated"})


def _require_eval_enabled(request: Request) -> None:
    settings: Settings = request.app.state.settings
    if not settings.enable_eval_endpoints:
        raise HTTPException(status_code=404, detail="Eval endpoints disabled")


eval_router = APIRouter(
    prefix="/api/eval",
    tags=["eval"],
    dependencies=[
        Depends(_require_eval_enabled),
        Depends(rate_limit_dependency("eval")),
    ],
)


def _map_tms_error(exc: TMSError) -> HTTPException:
    if isinstance(exc, TMSClientError):
        if exc.status_code in (401, 403):
            return HTTPException(status_code=401, detail="Invalid TMS API key")
        if exc.status_code == 404:
            return HTTPException(status_code=404, detail="Shipment or NDR not found in TMS")
        return HTTPException(status_code=exc.status_code or 400, detail=exc.safe_message)
    return HTTPException(status_code=502, detail="Upstream TMS error")


def _merge_ndr_and_shipment(
    *,
    awb: str,
    ndr: dict[str, Any] | None,
    shipment: dict[str, Any] | None,
) -> dict[str, Any]:
    """Assemble the canonical `ndr_event` dict from TMS `/v1/ndr` and/or `/v1/shipments/{awb}`."""
    base: dict[str, Any] = dict(ndr or {})
    ship: dict[str, Any] = dict(shipment or {})
    nested_ndr = ship.get("latest_ndr") or ship.get("ndr") or {}
    if isinstance(nested_ndr, dict):
        for k, v in nested_ndr.items():
            base.setdefault(k, v)

    base.setdefault("awb", ship.get("awb") or awb)
    base.setdefault("ndr_id", ship.get("ndr_id") or f"NDR-{awb}")
    base.setdefault("brand", ship.get("brand") or "default")
    base.setdefault("reason_code", ship.get("reason_code") or "CUSTOMER_NOT_REACHABLE")
    base.setdefault("payment_mode", ship.get("payment_mode") or "COD")
    base.setdefault("attempt_no", ship.get("attempt_no") or 1)
    base.setdefault("attempted_at", ship.get("attempted_at"))
    base.setdefault("courier_remark", ship.get("courier_remark"))
    if not base.get("customer") and isinstance(ship.get("customer"), dict):
        base["customer"] = ship["customer"]
    if not base.get("address") and isinstance(ship.get("address"), dict):
        base["address"] = ship["address"]
    if not base.get("items") and isinstance(ship.get("items"), list):
        base["items"] = ship["items"]
    return base


async def _fetch_eval_ndr_event(
    tms_client: TMSClient,
    *,
    api_key: str,
    awb: str,
) -> dict[str, Any]:
    """Fetch open NDR (or shipment fallback) from TMS using the evaluator's isolated API key."""
    try:
        ndr = await tms_client.get_ndr_by_awb(api_key, awb, status="open")
        if ndr is None:
            ndr = await tms_client.get_ndr_by_awb(api_key, awb, status=None)
        needs_shipment = ndr is None or not ndr.get("customer") or not ndr.get("address")
        shipment: dict[str, Any] | None = None
        if needs_shipment:
            shipment = await tms_client.get_shipment(api_key, awb)
    except TMSError as exc:
        raise _map_tms_error(exc) from exc

    if ndr is None and not shipment:
        raise HTTPException(status_code=404, detail="Shipment or open NDR not found in TMS")
    return _merge_ndr_and_shipment(awb=awb, ndr=ndr, shipment=shipment)


@eval_router.post("/conversations", response_model=EvalStartResponse)
async def start_eval_conversation(
    req: EvalStartRequest,
    request: Request,
    session: DbSession,
) -> EvalStartResponse:
    """Start (or idempotently resume) an evaluator conversation for a TMS AWB."""
    awb = req.awb.strip()
    api_key = req.tms_api_key.strip()
    if not awb or not api_key:
        raise HTTPException(status_code=422, detail="awb and tms_api_key must be non-empty")

    settings: Settings = request.app.state.settings
    tms_client: TMSClient = request.app.state.tms_client
    orchestrator: Orchestrator = request.app.state.orchestrator

    ndr_event = await _fetch_eval_ndr_event(tms_client, api_key=api_key, awb=awb)
    start_res = await orchestrator.start_conversation(
        session,
        api_key=api_key,
        ndr_event=ndr_event,
        is_eval=True,
    )

    conv = (
        await session.execute(
            select(Conversation).where(Conversation.id == start_res.conversation_id)
        )
    ).scalar_one_or_none()
    if conv is not None:
        if conv.status == "opted_out":
            conv.encrypted_eval_key = None
            conv.eval_key_expires_at = None
        else:
            conv.encrypted_eval_key = encrypt_eval_key(api_key, settings)
            conv.eval_key_expires_at = utc_now() + _EVAL_KEY_TTL
        await session.commit()

    return EvalStartResponse(
        conversation_id=str(start_res.conversation_id),
        messages=[EvalMessageItem(text=m["text"]) for m in start_res.messages],
    )


@eval_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=EvalMessageResponse,
)
async def post_eval_message(
    conversation_id: uuid.UUID,
    req: EvalMessageRequest,
    request: Request,
    session: DbSession,
) -> EvalMessageResponse:
    """Deliver one customer turn with synchronous TMS write-back and terminal key purge."""
    settings: Settings = request.app.state.settings
    orchestrator: Orchestrator = request.app.state.orchestrator

    conv = (
        await session.execute(select(Conversation).where(Conversation.id == conversation_id))
    ).scalar_one_or_none()
    if conv is None or not conv.is_eval:
        raise HTTPException(status_code=404, detail="Eval conversation not found")

    now_utc = utc_now()
    api_key = ""
    if conv.status != "opted_out":
        key_valid = (
            bool(conv.encrypted_eval_key)
            and conv.eval_key_expires_at is not None
            and as_utc(conv.eval_key_expires_at) > now_utc
        )
        if key_valid and conv.encrypted_eval_key is not None:
            try:
                api_key = decrypt_eval_key(conv.encrypted_eval_key, settings)
            except ValueError:
                key_valid = False

        if not key_valid:
            if conv.encrypted_eval_key is not None or conv.eval_key_expires_at is not None:
                conv.encrypted_eval_key = None
                conv.eval_key_expires_at = None
                await session.commit()
            if conv.status in _GRACE_STATUSES and not is_opt_out(req.text):
                api_key = ""
            else:
                raise HTTPException(
                    status_code=410,
                    detail="Eval session key expired; start a new conversation",
                )

    turn_res = await orchestrator.handle_customer_message(
        session,
        conversation_id=conv.id,
        text=req.text,
        api_key=api_key,
        sync_writeback=True,
    )

    if turn_res.status == "opted_out":
        refreshed = (
            await session.execute(select(Conversation).where(Conversation.id == conv.id))
        ).scalar_one_or_none()
        if refreshed is not None and (
            refreshed.encrypted_eval_key is not None or refreshed.eval_key_expires_at is not None
        ):
            refreshed.encrypted_eval_key = None
            refreshed.eval_key_expires_at = None
            await session.commit()

    return EvalMessageResponse(
        messages=[EvalMessageItem(text=m["text"]) for m in turn_res.messages]
    )
