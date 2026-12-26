"""Unified Orchestrator: single entry point for Simulator, Ops, /api/eval/* & /internal/tick."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.dates import today_ist
from app.agent.fsm import FSMContext, step_fsm
from app.agent.language import Language, detect_language
from app.agent.orchestrator_ops import OrchestratorOpsMixin
from app.agent.orchestrator_start import OrchestratorStartMixin
from app.agent.orchestrator_turn import OrchestratorTurnMixin
from app.agent.orchestrator_types import ReminderResult, StartResult, TurnResult, utc_now
from app.agent.templates import (
    render_already_resolved_ack,
    render_committed_success,
    render_no_promise_deflection,
    render_off_topic_redirect,
    render_tms_write_pending_or_escalated,
)
from app.db.models import Conversation
from app.llm.router import LLMRouter
from app.safety.guards import is_abusive_text, is_opt_out, violates_no_promise
from app.safety.pii import scrub_text_pii
from app.tms.client import TMSClient

__all__ = ["Orchestrator", "ReminderResult", "StartResult", "TurnResult"]


class Orchestrator(OrchestratorStartMixin, OrchestratorOpsMixin, OrchestratorTurnMixin):
    """Single unified conversation orchestrator for all channels and automated eval hooks."""

    def __init__(self, *, tms_client: TMSClient, llm_router: LLMRouter) -> None:
        self.tms_client = tms_client
        self.llm_router = llm_router

    async def handle_customer_message(
        self,
        session: AsyncSession,
        *,
        conversation_id: uuid.UUID,
        text: str,
        api_key: str,
        sync_writeback: bool = True,
        today_override: date | None = None,
    ) -> TurnResult:
        """Process one customer turn through the strict 9-step deterministic priority pipeline."""
        del sync_writeback

        conv = (
            await session.execute(select(Conversation).where(Conversation.id == conversation_id))
        ).scalar_one_or_none()
        if conv is None:
            raise KeyError(f"Conversation {conversation_id} not found")

        now_utc = utc_now()
        active_lang: Language = detect_language(text, fallback_lang=conv.active_language)
        conv.active_language = active_lang
        conv.last_customer_at = now_utc
        await self._append_message(
            session, conv=conv, sender="customer", text=text, detected_language=active_lang
        )

        # PRIORITY 1: Deterministic STOP / Opt-Out (RUNS BEFORE HUMAN TAKEOVER!)
        if is_opt_out(text):
            return await self._commit_opt_out(
                session, conv=conv, api_key=api_key, active_lang=active_lang, now_utc=now_utc
            )

        # PRIORITY 2 & 3: Human Takeover, Terminal, or Escalated Short-Circuit
        if (
            conv.owner == "human"
            or conv.status in ("opted_out", "escalated")
            or conv.fsm_state == "ESCALATED_HUMAN"
        ):
            await session.commit()
            return TurnResult(
                conversation_id=conv.id,
                messages=[],
                fsm_state=conv.fsm_state,
                status=conv.status,
                outcome_action=conv.outcome_action,
            )
        if conv.status in ("resolved", "rto_confirmed"):
            ack = render_already_resolved_ack(active_lang)
            await self._append_message(
                session,
                conv=conv,
                sender="bot",
                text=ack,
                detected_language=active_lang,
                metadata={"source": "template", "template": "already_resolved"},
            )
            conv.last_bot_at = now_utc
            await session.commit()
            return TurnResult(
                conversation_id=conv.id,
                messages=[{"text": ack}],
                fsm_state=conv.fsm_state,
                status=conv.status,
                outcome_action=conv.outcome_action,
            )

        brand_cfg = await self._load_brand_config(session, conv.brand)
        escalation_phone = brand_cfg.escalation_phone or "1800-123-4567"

        # PRIORITY 4 & 5: Severe Abuse -> Fast-Paths -> Bounded LLM Call #1
        if is_abusive_text(text):
            return await self._escalate_abuse(session, conv, active_lang, escalation_phone, now_utc)
        meta = dict(conv.address_meta or {})
        scrubbed_input = scrub_text_pii(text)
        ext, provider_used, model_used, used_local = await self._extract_intent(
            session, conv=conv, meta=meta, scrubbed_input=scrubbed_input, active_lang=active_lang
        )

        # PRIORITY 6: Guard Branches (LLM Opt-Out / Abuse / No-Promise / Off-Topic)
        if ext.is_opt_out or ext.intent == "opt_out":
            return await self._commit_opt_out(
                session,
                conv=conv,
                api_key=api_key,
                active_lang=active_lang,
                now_utc=now_utc,
                reason="llm_detected_opt_out",
            )
        if ext.is_abusive or ext.intent == "abuse":
            return await self._escalate_abuse(session, conv, active_lang, escalation_phone, now_utc)
        if ext.wants_discount_or_refund or ext.intent == "ask_discount_or_refund":
            reply = render_no_promise_deflection(active_lang)
            await self._append_message(
                session,
                conv=conv,
                sender="bot",
                text=reply,
                detected_language=active_lang,
                metadata={"source": "template", "template": "no_promise_deflection"},
            )
            conv.last_bot_at = now_utc
            await self._record_event(
                session,
                conv=conv,
                event_type="NO_PROMISE_DEFLECTED",
                actor="bot",
                details={"preserved_state": conv.fsm_state},
            )
            await session.commit()
            return TurnResult(
                conversation_id=conv.id,
                messages=[{"text": reply}],
                fsm_state=conv.fsm_state,
                status=conv.status,
                outcome_action="no_promise",
            )
        if ext.intent == "off_topic":
            reply = render_off_topic_redirect(active_lang)
            await self._append_message(
                session,
                conv=conv,
                sender="bot",
                text=reply,
                detected_language=active_lang,
                metadata={"source": "template", "template": "off_topic_redirect"},
            )
            conv.last_bot_at = now_utc
            await session.commit()
            return TurnResult(
                conversation_id=conv.id,
                messages=[{"text": reply}],
                fsm_state=conv.fsm_state,
                status=conv.status,
                outcome_action="redirect",
            )

        # PRIORITY 7 & 8: Cached Pincode Check -> Deterministic FSM -> Row-Locked Commit Gate
        pincode_info = await self._maybe_check_pincode(
            session, conv=conv, api_key=api_key, scrubbed_input=scrubbed_input, ext=ext
        )
        decision = step_fsm(
            FSMContext(
                fsm_state=conv.fsm_state,
                status=conv.status,
                reason_code=conv.reason_code,
                brand=conv.brand,
                payment_mode=conv.payment_mode,
                allowed_actions=list(brand_cfg.allowed_actions or []),
                escalation_phone=escalation_phone,
                active_language=active_lang,
                known_city=meta.get("city") or None,
                pending_action=dict(conv.pending_action or {}),
                address_meta=dict(conv.address_meta or {}),
                landmark_reprompts=conv.landmark_reprompts,
                today=today_override or today_ist(),
            ),
            raw_text=scrubbed_input,
            ext=ext,
            pincode_info=pincode_info,
        )
        conv, committed, write_failed, aborted, verified_payment_link = (
            await self._commit_confirmed_actions(
                session, conv=conv, decision=decision, api_key=api_key, now_utc=now_utc
            )
        )
        if aborted:
            await session.commit()
            return TurnResult(
                conversation_id=conv.id,
                messages=[],
                fsm_state=conv.fsm_state,
                status=conv.status,
                outcome_action=conv.outcome_action,
            )

        # PRIORITY 9: Apply State + Post-LLM No-Promise Filter + Persist Bot Message
        if write_failed:
            conv.fsm_state, conv.status = "ESCALATED_HUMAN", "escalated"
            conv.pending_action, conv.address_meta = decision.pending_action, decision.address_meta
            reply_text = render_tms_write_pending_or_escalated(active_lang, escalation_phone)
        else:
            conv.fsm_state, conv.status = decision.next_fsm_state, decision.next_status
            conv.pending_action, conv.address_meta = decision.pending_action, decision.address_meta
            conv.landmark_reprompts = decision.landmark_reprompts
            if decision.outcome_action:
                conv.outcome_action = decision.outcome_action
            reply_text = (
                render_committed_success(
                    active_lang, "payment-mode", payment_link=verified_payment_link
                )
                if verified_payment_link and "payment-mode" in committed
                else decision.reply_text
            )

        if violates_no_promise(reply_text):
            reply_text = render_no_promise_deflection(active_lang)
            await self._record_event(
                session,
                conv=conv,
                event_type="SAFETY_NOPROMISE_TRIGGERED",
                actor="system",
                details={"swapped_to_fallback_template": True},
            )
        await self._append_message(
            session,
            conv=conv,
            sender="bot",
            text=reply_text,
            detected_language=active_lang,
            metadata={
                "source": "template",
                "provider": provider_used,
                "model": model_used,
                "used_local_fast_path": used_local,
            },
        )
        conv.last_bot_at = now_utc
        if decision.event_type:
            await self._record_event(
                session,
                conv=conv,
                event_type=decision.event_type,
                actor="bot",
                details={"next_fsm_state": conv.fsm_state, "committed": committed},
            )
        await session.commit()
        return TurnResult(
            conversation_id=conv.id,
            messages=[{"text": reply_text}],
            fsm_state=conv.fsm_state,
            status=conv.status,
            outcome_action=conv.outcome_action,
            tms_actions_committed=committed,
        )
