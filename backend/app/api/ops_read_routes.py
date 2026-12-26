"""Read-only Ops Console routes: queue listing, incremental detail timeline, and Finance KPIs."""

from __future__ import annotations

import statistics
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbSession
from app.api.schemas import (
    ConversationDetailOut,
    ConversationListResponse,
    ConversationSummaryOut,
    LLMCreditStatusOut,
    MessageOut,
    MetricsOut,
    ShipmentEventOut,
)
from app.db.models import Conversation, LLMUsageLog, Message, ShipmentEvent
from app.llm.router import LLMRouter
from app.tms.outbox_store import as_utc

_RESCUED_OUTCOMES = ("reattempt", "address_update", "prepaid")
_WA_UTILITY_RATE_INR = 0.88

ops_read_router = APIRouter(prefix="/api", tags=["ops-read"])


def _safe_address_meta(raw_meta: dict[str, Any] | None) -> dict[str, Any]:
    """Strip internal reversible unit tokens before returning address metadata to Ops UI."""
    return {k: v for k, v in (raw_meta or {}).items() if k != "tokens"}


@ops_read_router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    session: DbSession,
    status: str | None = None,
    reason_code: str | None = None,
    brand: str | None = None,
    language: str | None = None,
    owner: str | None = None,
    awb: str | None = None,
    include_eval: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ConversationListResponse:
    """List paginated NDR conversations with filters (hides `is_eval=True` by default)."""
    filters: list[Any] = []
    if not include_eval:
        filters.append(Conversation.is_eval.is_(False))
    if status:
        filters.append(Conversation.status == status.strip())
    if reason_code:
        filters.append(Conversation.reason_code == reason_code.strip())
    if brand:
        filters.append(Conversation.brand == brand.strip())
    if language:
        filters.append(Conversation.active_language == language.strip())
    if owner:
        filters.append(Conversation.owner == owner.strip())
    if awb and awb.strip():
        filters.append(Conversation.awb.ilike(f"%{awb.strip()}%"))

    total = int(
        (await session.execute(select(func.count(Conversation.id)).where(*filters))).scalar_one()
    )
    rows = (
        (
            await session.execute(
                select(Conversation)
                .where(*filters)
                .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return ConversationListResponse(
        items=[ConversationSummaryOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@ops_read_router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation_detail(
    conversation_id: uuid.UUID,
    session: DbSession,
    since_id: int = Query(default=0, ge=0),
) -> ConversationDetailOut:
    """Fetch conversation metadata, incremental messages (`id > since_id`), and AWB timeline."""
    conv = (
        await session.execute(select(Conversation).where(Conversation.id == conversation_id))
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msgs = (
        (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conv.id, Message.id > since_id)
                .order_by(Message.id.asc())
            )
        )
        .scalars()
        .all()
    )
    events = (
        (
            await session.execute(
                select(ShipmentEvent)
                .where(
                    ShipmentEvent.tenant_hash == conv.tenant_hash,
                    ShipmentEvent.awb == conv.awb,
                )
                .order_by(ShipmentEvent.id.asc())
            )
        )
        .scalars()
        .all()
    )
    return ConversationDetailOut(
        conversation=ConversationSummaryOut.model_validate(conv),
        pending_action=dict(conv.pending_action or {}),
        address_meta=_safe_address_meta(conv.address_meta),
        messages=[MessageOut.model_validate(m) for m in msgs],
        events=[ShipmentEventOut.model_validate(e) for e in events],
    )


async def _compute_ttr_stats(
    session: AsyncSession, *, include_eval: bool
) -> tuple[float | None, float | None]:
    """Compute median and mean TTR (seconds) using Postgres PERCENTILE_CONT or SQLite fallback."""
    ttr_filter: list[Any] = [Conversation.resolved_at.is_not(None)]
    if not include_eval:
        ttr_filter.append(Conversation.is_eval.is_(False))

    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        start_expr = func.coalesce(Conversation.ndr_attempted_at, Conversation.created_at)
        ttr_sec = func.greatest(0.0, func.extract("epoch", Conversation.resolved_at - start_expr))
        row = (
            await session.execute(
                select(
                    func.percentile_cont(0.5).within_group(ttr_sec),
                    func.avg(ttr_sec),
                ).where(*ttr_filter)
            )
        ).one()
        median_val = round(float(row[0]), 2) if row[0] is not None else None
        mean_val = round(float(row[1]), 2) if row[1] is not None else None
        return median_val, mean_val

    rows = (
        await session.execute(
            select(
                Conversation.resolved_at,
                Conversation.ndr_attempted_at,
                Conversation.created_at,
            ).where(*ttr_filter)
        )
    ).all()
    durations: list[float] = []
    for resolved_at, ndr_attempted_at, created_at in rows:
        if resolved_at is None:
            continue
        start_dt = ndr_attempted_at or created_at
        if start_dt is None:
            continue
        durations.append(max(0.0, (as_utc(resolved_at) - as_utc(start_dt)).total_seconds()))
    if not durations:
        return None, None
    return round(float(statistics.median(durations)), 2), round(
        float(statistics.fmean(durations)), 2
    )


@ops_read_router.get("/metrics", response_model=MetricsOut)
async def get_metrics(
    request: Request,
    session: DbSession,
    include_eval: bool = False,
) -> MetricsOut:
    """Compute div-by-zero safe Ops & Finance KPIs (excludes `is_eval=True` by default)."""
    conv_filter: list[Any] = [] if include_eval else [Conversation.is_eval.is_(False)]
    llm_filter: list[Any] = [] if include_eval else [LLMUsageLog.is_eval.is_(False)]

    def _count_if(cond: Any) -> Any:
        return func.coalesce(func.sum(case((cond, 1), else_=0)), 0)

    counts_row = (
        await session.execute(
            select(
                func.count(Conversation.id),
                _count_if(Conversation.last_bot_at.is_not(None)),
                _count_if(Conversation.status.in_(("resolved", "rto_confirmed"))),
                _count_if(
                    and_(
                        Conversation.status == "resolved",
                        Conversation.outcome_action.in_(_RESCUED_OUTCOMES),
                    )
                ),
                _count_if(
                    or_(
                        Conversation.status == "rto_confirmed",
                        Conversation.outcome_action == "rto",
                    )
                ),
                _count_if(Conversation.status == "escalated"),
                _count_if(Conversation.status == "opted_out"),
                _count_if(Conversation.status == "open"),
            ).where(*conv_filter)
        )
    ).one()

    (
        total_ndrs,
        contacted,
        resolved,
        rescued_count,
        rto_count,
        escalated_count,
        opted_out_count,
        open_count,
    ) = (int(v or 0) for v in counts_row)
    rescued_pct = round(100.0 * rescued_count / total_ndrs, 2) if total_ndrs > 0 else 0.0

    median_ttr, mean_ttr = await _compute_ttr_stats(session, include_eval=include_eval)
    raw_llm_cost = (
        await session.execute(
            select(func.coalesce(func.sum(LLMUsageLog.cost_inr), 0)).where(*llm_filter)
        )
    ).scalar_one()
    est_llm_cost_inr = round(float(raw_llm_cost or 0.0), 6)
    blended_cost = (
        round((est_llm_cost_inr + contacted * _WA_UTILITY_RATE_INR) / rescued_count, 4)
        if rescued_count > 0
        else 0.0
    )

    llm_router: LLMRouter | None = getattr(request.app.state, "llm_router", None)
    credit_dict = (
        llm_router.get_credit_status()
        if llm_router is not None
        else {
            "primary_provider": request.app.state.settings.primary_llm,
            "fallback_provider": request.app.state.settings.fallback_llm,
            "active_provider": request.app.state.settings.primary_llm,
            "primary_credit_exhausted": False,
            "sim_budget_tripped": False,
            "eval_budget_tripped": False,
            "last_alert_reason": None,
            "last_alert_at_ist": None,
        }
    )

    return MetricsOut(
        total_ndrs=total_ndrs,
        contacted=contacted,
        resolved=resolved,
        rescued_count=rescued_count,
        rescued_pct=rescued_pct,
        rto_count=rto_count,
        escalated_count=escalated_count,
        opted_out_count=opted_out_count,
        open_count=open_count,
        median_ttr_seconds=median_ttr,
        mean_ttr_seconds=mean_ttr,
        est_llm_cost_inr=est_llm_cost_inr,
        est_blended_cost_per_rescued_inr=blended_cost,
        include_eval=include_eval,
        llm_credit_status=LLMCreditStatusOut(**credit_dict),
    )
