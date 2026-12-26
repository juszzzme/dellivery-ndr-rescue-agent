"""Intent extraction, pincode check, and row-locked TMS commit helpers for `Orchestrator`."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.fsm import FSMDecision, PincodeCheckInfo, extract_pincode_candidate
from app.agent.language import Language
from app.agent.orchestrator_types import EXTRACTION_SYSTEM_PROMPT, PURE_CONFIRM_YES_RE
from app.db.models import Conversation
from app.llm.base import ExtractionResult, LLMError
from app.llm.router import LLMRouter
from app.safety.pii import (
    first_name_only,
    sanitize_untrusted_field,
    tokenize_units,
    try_parse_address_locally,
)
from app.tms.client import TMSClient, TMSError
from app.tms.outbox import execute_tms_write


class OrchestratorTurnMixin:
    """Handles fast-path/LLM extraction, cached pincode lookups, and row-locked outbox commits."""

    tms_client: TMSClient
    llm_router: LLMRouter

    async def _extract_intent(
        self,
        session: AsyncSession,
        *,
        conv: Conversation,
        meta: dict[str, Any],
        scrubbed_input: str,
        active_lang: Language,
    ) -> tuple[ExtractionResult, str, str, bool]:
        local_addr = (
            try_parse_address_locally(scrubbed_input)
            if conv.fsm_state in ("OPEN_NDR", "COLLECTING_ADDRESS")
            and (conv.reason_code == "ADDRESS_ISSUE" or conv.fsm_state == "COLLECTING_ADDRESS")
            else None
        )
        provider_used, model_used, used_local = "local", "deterministic", False
        if conv.fsm_state == "AWAITING_CONFIRMATION" and PURE_CONFIRM_YES_RE.match(
            scrubbed_input.strip()
        ):
            used_local = True
            ext = ExtractionResult(
                intent="confirm_yes", detected_language=active_lang, confidence=0.99
            )
        elif local_addr is not None:
            used_local = True
            ext = ExtractionResult(
                intent="provide_address",
                detected_language=active_lang,
                address_line1=local_addr.line1,
                landmark=local_addr.landmark,
                pincode_raw=local_addr.pincode,
                confidence=0.98,
            )
        else:
            tokenized_input, updated_tokens = tokenize_units(
                scrubbed_input, existing_tokens=dict(meta.get("tokens") or {})
            )
            meta["tokens"] = updated_tokens
            conv.address_meta = meta
            safe_ctx = {
                "customer_first_name": first_name_only(conv.customer_first_name),
                "brand": conv.brand,
                "reason_code": conv.reason_code,
                "payment_mode": conv.payment_mode,
                "fsm_state": conv.fsm_state,
                "active_language": active_lang,
                "city": meta.get("city") or "",
                "courier_remark": sanitize_untrusted_field(meta.get("courier_remark")),
            }
            ctx_json = json.dumps(safe_ctx, ensure_ascii=False)
            user_prompt = f"Context (non-PII): {ctx_json}\nCustomer message: {tokenized_input}"
            try:
                ext, usage = await self.llm_router.extract(
                    system_prompt=EXTRACTION_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    session=session,
                    conversation_id=conv.id,
                    is_eval=conv.is_eval,
                )
                provider_used, model_used = usage.provider, usage.model
                if usage.provider != self.llm_router.primary.provider_name:
                    await self._record_event(  # type: ignore[attr-defined]
                        session,
                        conv=conv,
                        event_type="LLM_FAILOVER",
                        actor="system",
                        details={
                            "from_provider": self.llm_router.primary.provider_name,
                            "to_provider": usage.provider,
                        },
                    )
            except LLMError:
                ext = ExtractionResult(
                    intent="unclear", detected_language=active_lang, confidence=0.0
                )

        await self._record_event(  # type: ignore[attr-defined]
            session,
            conv=conv,
            event_type="INTENT_EXTRACTED",
            actor="bot",
            details={
                "intent": ext.intent,
                "detected_language": active_lang,
                "confidence": ext.confidence,
                "provider": provider_used,
                "used_local_fast_path": used_local,
            },
        )
        return ext, provider_used, model_used, used_local

    async def _maybe_check_pincode(
        self,
        session: AsyncSession,
        *,
        conv: Conversation,
        api_key: str,
        scrubbed_input: str,
        ext: ExtractionResult,
    ) -> PincodeCheckInfo | None:
        cand_pin = extract_pincode_candidate(scrubbed_input, ext)
        if cand_pin is None or len(cand_pin) != 6 or cand_pin.startswith("0"):
            return None
        try:
            pin_resp = await self.tms_client.check_pincode(api_key, cand_pin)
            info = PincodeCheckInfo(
                pincode=cand_pin,
                valid=bool(pin_resp.get("valid", True)),
                serviceable=bool(pin_resp.get("serviceable", False)),
                city=pin_resp.get("city"),
            )
            await self._record_event(  # type: ignore[attr-defined]
                session,
                conv=conv,
                event_type="PINCODE_CHECKED",
                actor="bot",
                details={"pincode": cand_pin, "serviceable": info.serviceable},
            )
            return info
        except TMSError:
            await self._record_event(  # type: ignore[attr-defined]
                session,
                conv=conv,
                event_type="PINCODE_CHECK_FAILED",
                actor="system",
                details={"pincode": cand_pin},
            )
            return None

    async def _commit_confirmed_actions(
        self,
        session: AsyncSession,
        *,
        conv: Conversation,
        decision: FSMDecision,
        api_key: str,
        now_utc: datetime,
    ) -> tuple[Conversation, list[str], bool, bool, str | None]:
        """Row-lock conversation, verify `owner == 'bot'`, and run crash-safe TMS writes.

        Returns `(conv, committed_actions, write_failed, aborted_by_human, verified_payment_link)`.
        """
        if not decision.commit_actions:
            return conv, [], False, False, None

        locked = await self._lock_conversation(session, conv.id)  # type: ignore[attr-defined]
        if locked is None:
            raise KeyError(f"Conversation {conv.id} disappeared mid-turn")
        await session.refresh(locked)
        conv = locked
        if conv.owner != "bot":
            return conv, [], False, True, None

        conv.version += 1
        committed: list[str] = []
        write_failed = False
        verified_payment_link: str | None = None
        for action_name, action_payload in decision.commit_actions:
            try:
                outbox_res = await execute_tms_write(
                    session,
                    self.tms_client,
                    api_key=api_key,
                    awb=conv.awb,
                    ndr_id=conv.ndr_id,
                    action=action_name,
                    payload=action_payload,
                    conversation_id=conv.id,
                    actor="bot",
                    nonce=conv.version,
                )
            except TMSError as exc:
                write_failed = True
                await self._record_event(  # type: ignore[attr-defined]
                    session,
                    conv=conv,
                    event_type="TMS_WRITE_FAILED",
                    actor="system",
                    details={
                        "action": action_name,
                        "error_type": type(exc).__name__,
                        "status_code": exc.status_code,
                    },
                )
                break
            if outbox_res.status == "COMMITTED":
                committed.append(action_name)
                if action_name == "payment-mode":
                    raw_link = str(outbox_res.tms_response.get("payment_link") or "").strip()
                    if raw_link.startswith(("https://", "http://")):
                        verified_payment_link = raw_link
            else:
                write_failed = True
                await self._record_event(  # type: ignore[attr-defined]
                    session,
                    conv=conv,
                    event_type=f"TMS_WRITE_{outbox_res.status}",
                    actor="system",
                    details={
                        "action": action_name,
                        "idempotency_key": outbox_res.idempotency_key,
                    },
                )
                break
        if not write_failed:
            conv.resolved_at = now_utc
        return conv, committed, write_failed, False, verified_payment_link
