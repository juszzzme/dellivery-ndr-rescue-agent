"""Idempotent NDR ingestion and Turn-0 opening message helper for `Orchestrator`."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.language import normalize_language
from app.agent.orchestrator_types import StartResult, parse_iso_dt, utc_now
from app.agent.templates import render_turn0
from app.db.models import Conversation, Message
from app.safety.pii import first_name_only, hash_phone, mask_phone, sanitize_untrusted_field
from app.tms.rate_limiter import tenant_hash_for_key


class OrchestratorStartMixin:
    """Handles idempotent NDR conversation startup and Turn-0 emission."""

    async def start_conversation(
        self,
        session: AsyncSession,
        *,
        api_key: str,
        ndr_event: dict[str, Any],
        is_eval: bool = False,
    ) -> StartResult:
        """Idempotently start a conversation for an NDR event and emit deterministic Turn-0."""
        tenant_hash = tenant_hash_for_key(api_key)
        awb = str(ndr_event["awb"]).strip()
        ndr_id = str(ndr_event["ndr_id"]).strip()

        existing = (
            await session.execute(
                select(Conversation).where(
                    Conversation.tenant_hash == tenant_hash,
                    Conversation.awb == awb,
                    Conversation.ndr_id == ndr_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            bot_msgs = (
                (
                    await session.execute(
                        select(Message)
                        .where(Message.conversation_id == existing.id, Message.sender == "bot")
                        .order_by(Message.id.asc())
                    )
                )
                .scalars()
                .all()
            )
            return StartResult(
                conversation_id=existing.id,
                messages=[{"text": m.text} for m in bot_msgs[:1]],
                already_existed=True,
                opted_out=existing.status == "opted_out",
            )

        customer = ndr_event.get("customer") or {}
        address = ndr_event.get("address") or {}
        raw_phone = str(customer.get("phone") or "")
        phone_hash_val = hash_phone(raw_phone)
        first_name = first_name_only(customer.get("name"))
        brand = str(ndr_event.get("brand") or "default").strip()
        reason_code = str(ndr_event.get("reason_code") or "CUSTOMER_NOT_REACHABLE").strip()
        payment_mode = str(ndr_event.get("payment_mode") or "COD").strip().upper()
        attempt_no = int(ndr_event.get("attempt_no") or 1)
        pref_lang = normalize_language(customer.get("preferred_language"), default="en")
        already_opted_out = await self._is_phone_opted_out(  # type: ignore[attr-defined]
            session, tenant_hash=tenant_hash, phone_hash=phone_hash_val
        )

        conv = Conversation(
            tenant_hash=tenant_hash,
            awb=awb,
            ndr_id=ndr_id,
            brand=brand,
            reason_code=reason_code,
            payment_mode=payment_mode,
            attempt_no=attempt_no,
            customer_first_name=first_name,
            phone_hash=phone_hash_val,
            phone_masked=mask_phone(raw_phone),
            preferred_language=customer.get("preferred_language"),
            active_language=pref_lang,
            fsm_state="OPTED_OUT" if already_opted_out else "OPEN_NDR",
            owner="bot",
            status="opted_out" if already_opted_out else "open",
            outcome_action="opt_out" if already_opted_out else None,
            pending_action={},
            address_meta={
                "city": str(address.get("city") or ""),
                "pincode": str(address.get("pincode") or ""),
                "courier_remark": sanitize_untrusted_field(ndr_event.get("courier_remark")),
                "tokens": {},
            },
            is_eval=is_eval,
            ndr_attempted_at=parse_iso_dt(ndr_event.get("attempted_at")),
        )
        session.add(conv)
        await session.flush()
        await self._record_event(  # type: ignore[attr-defined]
            session,
            conv=conv,
            event_type="NDR_INGESTED",
            actor="system",
            details={"reason_code": reason_code, "attempt_no": attempt_no, "is_eval": is_eval},
        )
        if already_opted_out:
            await session.commit()
            return StartResult(conversation_id=conv.id, messages=[], opted_out=True)

        brand_cfg = await self._load_brand_config(session, brand)  # type: ignore[attr-defined]
        turn0_text = render_turn0(
            lang=pref_lang,
            first_name=first_name,
            brand=brand,
            items=ndr_event.get("items") or [],
            reason_code=reason_code,
            attempt_no=attempt_no,
            payment_mode=payment_mode,
            allowed_actions=list(brand_cfg.allowed_actions or []),
        )
        await self._append_message(  # type: ignore[attr-defined]
            session,
            conv=conv,
            sender="bot",
            text=turn0_text,
            detected_language=pref_lang,
            metadata={"source": "template", "template": "turn0"},
        )
        conv.last_bot_at = utc_now()
        await session.commit()
        return StartResult(conversation_id=conv.id, messages=[{"text": turn0_text}])
