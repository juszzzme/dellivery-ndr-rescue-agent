"""Database, opt-out, abuse escalation, and reminder helpers shared by `Orchestrator`."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.language import Language, normalize_language
from app.agent.orchestrator_types import ReminderResult, TurnResult, utc_now
from app.agent.templates import (
    render_abuse_close,
    render_no_reply_escalation,
    render_opt_out_confirmation,
    render_reminder,
)
from app.db.models import BrandConfig, Conversation, Message, OptOut, ShipmentEvent
from app.safety.pii import scrub_text_pii
from app.tms.client import TMSClient, TMSError
from app.tms.outbox import execute_tms_write


class OrchestratorOpsMixin:
    """Encapsulates persistence, locking, opt-out commit, abuse escalation, and reminders."""

    tms_client: TMSClient

    async def _load_brand_config(self, session: AsyncSession, brand_name: str) -> BrandConfig:
        for candidate in (brand_name, "default"):
            row = (
                await session.execute(
                    select(BrandConfig).where(BrandConfig.brand_name == candidate)
                )
            ).scalar_one_or_none()
            if row is not None:
                return row
        return BrandConfig(
            brand_name="default",
            tone="friendly",
            allowed_actions=["reattempt", "address", "prepaid", "rto"],
            supported_languages=["en", "hinglish", "hi", "ta"],
            max_reminders=1,
            escalation_phone="1800-123-4567",
        )

    async def _is_phone_opted_out(
        self, session: AsyncSession, *, tenant_hash: str, phone_hash: str
    ) -> bool:
        stmt = select(OptOut.id).where(
            OptOut.tenant_hash == tenant_hash, OptOut.phone_hash == phone_hash
        )
        return (await session.execute(stmt)).scalar_one_or_none() is not None

    async def _lock_conversation(
        self, session: AsyncSession, conversation_id: uuid.UUID
    ) -> Conversation | None:
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        bind = session.get_bind()
        if bind is not None and bind.dialect.name != "sqlite":
            stmt = stmt.with_for_update()
        return (await session.execute(stmt)).scalar_one_or_none()

    async def _record_event(
        self,
        session: AsyncSession,
        *,
        conv: Conversation,
        event_type: str,
        actor: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        session.add(
            ShipmentEvent(
                tenant_hash=conv.tenant_hash,
                awb=conv.awb,
                conversation_id=conv.id,
                event_type=event_type,
                actor=actor,
                details=details or {},
            )
        )

    async def _append_message(
        self,
        session: AsyncSession,
        *,
        conv: Conversation,
        sender: str,
        text: str,
        detected_language: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Message:
        msg = Message(
            conversation_id=conv.id,
            sender=sender,
            text=scrub_text_pii(text),
            detected_language=detected_language,
            msg_metadata=metadata or {},
        )
        session.add(msg)
        return msg

    async def _commit_opt_out(
        self,
        session: AsyncSession,
        *,
        conv: Conversation,
        api_key: str,
        active_lang: Language,
        now_utc: datetime,
        reason: str = "customer_stop",
    ) -> TurnResult:
        if conv.status == "opted_out":
            await session.commit()
            return TurnResult(
                conversation_id=conv.id,
                messages=[],
                fsm_state=conv.fsm_state,
                status=conv.status,
                outcome_action="opt_out",
            )

        if not await self._is_phone_opted_out(
            session, tenant_hash=conv.tenant_hash, phone_hash=conv.phone_hash
        ):
            session.add(
                OptOut(
                    tenant_hash=conv.tenant_hash,
                    phone_hash=conv.phone_hash,
                    awb=conv.awb,
                    reason=reason,
                )
            )
        conv.version += 1
        is_committed = False
        try:
            outbox_res = await execute_tms_write(
                session,
                self.tms_client,
                api_key=api_key,
                awb=conv.awb,
                ndr_id=conv.ndr_id,
                action="opt-out",
                payload={},
                conversation_id=conv.id,
                actor="bot",
                nonce=conv.version,
            )
            is_committed = outbox_res.status == "COMMITTED"
        except TMSError:
            is_committed = False

        conv.fsm_state = "OPTED_OUT"
        conv.status = "opted_out"
        conv.outcome_action = "opt_out"
        conv.resolved_at = now_utc
        reply = render_opt_out_confirmation(active_lang)
        await self._append_message(
            session,
            conv=conv,
            sender="bot",
            text=reply,
            detected_language=active_lang,
            metadata={"source": "template", "template": "opt_out_confirmation"},
        )
        conv.last_bot_at = now_utc
        await self._record_event(
            session,
            conv=conv,
            event_type="OPT_OUT_COMMITTED",
            actor="bot",
            details={
                "pre_takeover_override": conv.owner == "human",
                "tms_committed": is_committed,
                "reason": reason,
            },
        )
        await session.commit()
        return TurnResult(
            conversation_id=conv.id,
            messages=[{"text": reply}],
            fsm_state=conv.fsm_state,
            status=conv.status,
            outcome_action="opt_out",
            tms_actions_committed=["opt-out"] if is_committed else [],
        )

    async def _escalate_abuse(
        self,
        session: AsyncSession,
        conv: Conversation,
        active_lang: Language,
        escalation_phone: str,
        now_utc: datetime,
    ) -> TurnResult:
        conv.fsm_state = "ESCALATED_HUMAN"
        conv.status = "escalated"
        conv.outcome_action = "close_politely"
        reply = render_abuse_close(active_lang, escalation_phone)
        await self._append_message(
            session,
            conv=conv,
            sender="bot",
            text=reply,
            detected_language=active_lang,
            metadata={"source": "template", "template": "abuse_close"},
        )
        conv.last_bot_at = now_utc
        await self._record_event(
            session, conv=conv, event_type="ESCALATED_ABUSE", actor="bot", details={"tms_writes": 0}
        )
        await session.commit()
        return TurnResult(
            conversation_id=conv.id,
            messages=[{"text": reply}],
            fsm_state=conv.fsm_state,
            status=conv.status,
            outcome_action="close_politely",
        )

    async def send_reminder_or_escalate(
        self, session: AsyncSession, *, conversation_id: uuid.UUID, allow_eval: bool = False
    ) -> ReminderResult:
        """Send <= max_reminders follow-up, or escalate to human Ops if already reminded."""
        conv = await self._lock_conversation(session, conversation_id)
        if (
            conv is None
            or conv.status != "open"
            or conv.owner != "bot"
            or (conv.is_eval and not allow_eval)
        ):
            return ReminderResult(conversation_id=conversation_id, action="skipped")
        if await self._is_phone_opted_out(
            session, tenant_hash=conv.tenant_hash, phone_hash=conv.phone_hash
        ):
            return ReminderResult(conversation_id=conversation_id, action="skipped")

        brand_cfg = await self._load_brand_config(session, conv.brand)
        lang: Language = normalize_language(conv.active_language, default="en")
        now_utc = utc_now()

        if conv.reminder_sent_count < brand_cfg.max_reminders:
            conv.reminder_sent_count += 1
            msg_text = render_reminder(lang, conv.customer_first_name, conv.brand)
            await self._append_message(
                session,
                conv=conv,
                sender="bot",
                text=msg_text,
                detected_language=lang,
                metadata={"source": "template", "template": "reminder"},
            )
            conv.last_bot_at = now_utc
            await self._record_event(
                session,
                conv=conv,
                event_type="REMINDER_SENT",
                actor="system",
                details={"reminder_sent_count": conv.reminder_sent_count},
            )
            await session.commit()
            return ReminderResult(
                conversation_id=conv.id, action="reminder_sent", messages=[{"text": msg_text}]
            )

        conv.fsm_state = "ESCALATED_HUMAN"
        conv.status = "escalated"
        conv.outcome_action = "no_reply"
        esc_text = render_no_reply_escalation(lang, brand_cfg.escalation_phone or "1800-123-4567")
        await self._append_message(
            session,
            conv=conv,
            sender="bot",
            text=esc_text,
            detected_language=lang,
            metadata={"source": "template", "template": "no_reply_escalation"},
        )
        conv.last_bot_at = now_utc
        await self._record_event(
            session,
            conv=conv,
            event_type="ESCALATED_NO_REPLY",
            actor="system",
            details={"reminder_sent_count": conv.reminder_sent_count},
        )
        await session.commit()
        return ReminderResult(
            conversation_id=conv.id, action="escalated", messages=[{"text": esc_text}]
        )
