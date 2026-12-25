"""Pure deterministic Hybrid FSM for NDR resolution (IST/Sunday, addresses, confirmation)."""

from __future__ import annotations

import re

from app.agent.address_rules import (
    PincodeCheckInfo,
    extract_pincode_candidate,
    handle_address_step,
    is_deliverable_line1,
    is_self_locating_place,
)
from app.agent.dates import today_ist, valid_reattempt_dates, validate_reattempt_date
from app.agent.fsm_types import (
    FSMContext,
    FSMDecision,
    build_commit_actions,
    resolve_candidate_date,
)
from app.agent.templates import (
    render_ask_slot_or_date,
    render_clarify_refusal,
    render_committed_success,
    render_confirmation_echo,
    render_sunday_rejection,
    render_vague_address_escalation,
)
from app.llm.base import ExtractionResult

__all__ = [
    "FSMContext",
    "FSMDecision",
    "PincodeCheckInfo",
    "extract_pincode_candidate",
    "is_deliverable_line1",
    "is_self_locating_place",
    "step_fsm",
]

_CONFIRM_YES_RE = re.compile(
    r"(?:\b(?:yes|yep|yeah|correct|confirm|confirmed|ok|okay|sure|fine|right|"
    r"haan|haa|ha|sahi|theek|thik|kar\s*do|kardo|aam|aama|sari|seri)\b"
    r"|हाँ|हां|सही|ठीक|ஆம்|சரி)",
    re.IGNORECASE,
)
_CONFIRM_NO_RE = re.compile(
    r"(?:\b(?:no|nope|wrong|nahi|nahin|galat|illai|illa|venam|vendam)\b|नहीं|गलत|இல்லை)",
    re.IGNORECASE,
)


def step_fsm(
    ctx: FSMContext,
    *,
    raw_text: str,
    ext: ExtractionResult,
    pincode_info: PincodeCheckInfo | None = None,
) -> FSMDecision:
    """Execute one pure deterministic FSM step."""
    lang = ctx.active_language
    pending = dict(ctx.pending_action or {})
    meta = dict(ctx.address_meta or {})
    tokens: dict[str, str] = dict(meta.get("tokens") or {})
    landmark_reprompts = ctx.landmark_reprompts
    today = ctx.today or today_ist()
    valid_dates = valid_reattempt_dates(today)

    cand_date, cand_slot = resolve_candidate_date(ext, raw_text, today)
    cand_pin = extract_pincode_candidate(raw_text, ext)
    has_new_slot_data = cand_date is not None or cand_slot is not None
    has_new_addr_data = bool(ext.address_line1 or ext.landmark or cand_pin)

    # 1. Handle AWAITING_CONFIRMATION (Confirm OR Mid-Confirmation Correction)
    if ctx.fsm_state == "AWAITING_CONFIRMATION":
        is_correction = (
            ext.intent == "confirm_no_or_correct"
            or has_new_slot_data
            or has_new_addr_data
            or ext.wants_prepaid
            or ext.intent == "refuse_order"
        )
        is_yes = ext.intent == "confirm_yes" or (
            bool(_CONFIRM_YES_RE.search(raw_text)) and not _CONFIRM_NO_RE.search(raw_text)
        )
        if is_yes and not is_correction and pending.get("type"):
            commit_actions, outcome_action = build_commit_actions(pending, tokens)
            action_type = str(pending["type"])
            next_status = "rto_confirmed" if action_type == "rto" else "resolved"
            next_state = "RTO_CONFIRMED" if action_type == "rto" else "RESOLVED"
            return FSMDecision(
                next_fsm_state=next_state,
                next_status=next_status,
                pending_action=pending,
                address_meta=meta,
                landmark_reprompts=landmark_reprompts,
                reply_text=render_committed_success(lang, action_type),
                commit_actions=commit_actions,
                outcome_action=outcome_action,
                event_type="CUSTOMER_CONFIRMED",
            )
        if ext.intent == "confirm_no_or_correct" and not (
            has_new_slot_data or has_new_addr_data or ext.wants_prepaid
        ):
            return FSMDecision(
                next_fsm_state=(
                    "COLLECTING_SLOT" if pending.get("type") == "reattempt" else "OPEN_NDR"
                ),
                next_status="open",
                pending_action={},
                address_meta=meta,
                landmark_reprompts=landmark_reprompts,
                reply_text=render_ask_slot_or_date(lang, valid_dates, missing="both"),
                event_type="CONFIRMATION_DECLINED",
            )

    # 2. Prepaid Switch Branch (with PREPAID Guard)
    can_prepaid = ctx.payment_mode.upper() == "COD" and "prepaid" in ctx.allowed_actions
    if (ext.wants_prepaid or ext.intent == "switch_prepaid") and can_prepaid:
        new_pending = {"type": "payment-mode", "mode": "prepaid"}
        return FSMDecision(
            next_fsm_state="AWAITING_CONFIRMATION",
            next_status="open",
            pending_action=new_pending,
            address_meta=meta,
            landmark_reprompts=landmark_reprompts,
            reply_text=render_confirmation_echo(
                lang=lang, action_type="payment-mode", pending=new_pending
            ),
            event_type="AWAITING_CONFIRMATION",
        )

    # 3. CUSTOMER_REFUSED Clarification vs Explicit RTO
    if ext.intent == "uncertain_order":
        return FSMDecision(
            next_fsm_state="CLARIFYING_REFUSAL",
            next_status="open",
            pending_action=pending,
            address_meta=meta,
            landmark_reprompts=landmark_reprompts,
            reply_text=render_clarify_refusal(lang, ctx.brand),
            event_type="CLARIFYING_REFUSAL",
        )

    if ext.intent == "refuse_order" and not has_new_slot_data and not has_new_addr_data:
        if "rto" not in ctx.allowed_actions:
            return FSMDecision(
                next_fsm_state="ESCALATED_HUMAN",
                next_status="escalated",
                pending_action=pending,
                address_meta=meta,
                landmark_reprompts=landmark_reprompts,
                reply_text=render_vague_address_escalation(lang, ctx.escalation_phone),
                outcome_action="escalated_brand_policy",
                event_type="ESCALATED_BRAND_POLICY",
            )
        new_pending = {"type": "rto", "reason": "customer_refused"}
        return FSMDecision(
            next_fsm_state="AWAITING_CONFIRMATION",
            next_status="open",
            pending_action=new_pending,
            address_meta=meta,
            landmark_reprompts=landmark_reprompts,
            reply_text=render_confirmation_echo(lang=lang, action_type="rto", pending=new_pending),
            event_type="AWAITING_CONFIRMATION",
        )

    # 4. Flexible Indian Address & 3-Step Pincode Gate
    is_address_flow = (
        ctx.fsm_state == "COLLECTING_ADDRESS"
        or ext.intent == "provide_address"
        or has_new_addr_data
        or (ctx.reason_code == "ADDRESS_ISSUE" and not has_new_slot_data)
    )
    if is_address_flow:
        return handle_address_step(
            ctx,
            ext=ext,
            pending=pending,
            meta=meta,
            tokens=tokens,
            cand_pin=cand_pin,
            cand_date=cand_date,
            cand_slot=cand_slot,
            pincode_info=pincode_info,
            today=today,
        )

    # 5. Reattempt Date & Slot Flow (IST + Sunday Exclusion)
    if cand_slot:
        pending["slot"] = cand_slot
    if cand_date is not None:
        v = validate_reattempt_date(cand_date, today=today)
        if not v.is_valid:
            pending["type"] = "reattempt"
            pending["date"] = v.suggested_date.isoformat()
            if v.reason == "sunday_not_allowed":
                next_state = "AWAITING_CONFIRMATION" if pending.get("slot") else "COLLECTING_SLOT"
                return FSMDecision(
                    next_fsm_state=next_state,
                    next_status="open",
                    pending_action=pending,
                    address_meta=meta,
                    landmark_reprompts=landmark_reprompts,
                    reply_text=render_sunday_rejection(lang, v.suggested_date, pending.get("slot")),
                    event_type="SUNDAY_REJECTED",
                )
            return FSMDecision(
                next_fsm_state="COLLECTING_SLOT",
                next_status="open",
                pending_action=pending,
                address_meta=meta,
                landmark_reprompts=landmark_reprompts,
                reply_text=render_ask_slot_or_date(lang, valid_dates, missing="both"),
                event_type="DATE_OUT_OF_WINDOW",
            )
        pending["date"] = v.suggested_date.isoformat()

    pending["type"] = "reattempt"
    if pending.get("date") and pending.get("slot"):
        return FSMDecision(
            next_fsm_state="AWAITING_CONFIRMATION",
            next_status="open",
            pending_action=pending,
            address_meta=meta,
            landmark_reprompts=landmark_reprompts,
            reply_text=render_confirmation_echo(
                lang=lang, action_type="reattempt", pending=pending
            ),
            event_type="AWAITING_CONFIRMATION",
        )

    missing = "slot" if pending.get("date") else "both"
    return FSMDecision(
        next_fsm_state="COLLECTING_SLOT",
        next_status="open",
        pending_action=pending,
        address_meta=meta,
        landmark_reprompts=landmark_reprompts,
        reply_text=render_ask_slot_or_date(lang, valid_dates, missing=missing),
        event_type="COLLECTING_SLOT",
    )
