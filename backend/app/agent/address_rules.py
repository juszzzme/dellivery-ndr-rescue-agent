"""Pure Indian address completeness, pincode validation, and self-locating landmark rules."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from app.agent.dates import validate_reattempt_date
from app.agent.templates import (
    render_ask_landmark,
    render_ask_pincode,
    render_ask_specific_address,
    render_confirmation_echo,
    render_invalid_pincode,
    render_unserviceable_pincode,
    render_vague_address_escalation,
)
from app.llm.base import ExtractionResult
from app.safety.pii import detokenize_units

if TYPE_CHECKING:
    from app.agent.fsm import FSMContext, FSMDecision

_PIN_5_TO_7_RE = re.compile(r"(?<!\d)(\d{5,7})(?!\d)")

_GENERIC_UNUSABLE_LINE1: frozenset[str] = frozenset(
    {
        "same",
        "same address",
        "home",
        "my home",
        "my house",
        "house",
        "ghar",
        "mera ghar",
        "office",
        "my office",
        "here",
        "idk",
        "dont know",
        "don't know",
        "call me",
        "call me when you reach",
        "just call me",
        "just call me when you reach",
        "deliver here",
    }
)

_SELF_LOCATING_PLACE_RE = re.compile(
    r"\b(?:"
    r"college|university|institute|iit|nit|vit|iiit|bits|hostel|pg\b|"
    r"tech\s*park|it\s*park|business\s*park|hospital|clinic|mall|"
    r"railway\s*station|metro\s*station|station|airport|bus\s*stand|"
    r"main\s*gate|gate\s*\d+|campus|complex|plaza|tower|infotech|infosys|tcs|wipro"
    r")\b",
    re.IGNORECASE,
)


@dataclass
class PincodeCheckInfo:
    """Result of cached `GET /v1/pincodes/{pincode}` passed into the pure FSM."""

    pincode: str
    valid: bool
    serviceable: bool
    city: str | None = None


def is_deliverable_line1(line1: str | None, known_city: str | None = None) -> bool:
    """Return True if `line1` names a specific deliverable Indian location."""
    if not line1:
        return False
    cleaned = re.sub(r"\s+", " ", line1).strip(" ,.-")
    if len(re.sub(r"\s+", "", cleaned)) < 5 or cleaned.isdigit():
        return False
    lowered = cleaned.lower()
    if lowered in _GENERIC_UNUSABLE_LINE1:
        return False
    if known_city and lowered == known_city.strip().lower():
        return False
    if re.search(r"\bcall\s+me\b", lowered) and len(lowered.split()) <= 8:
        return False
    return True


def is_self_locating_place(line1: str | None) -> bool:
    """Return True if `line1` names a self-locating place (college/hostel/tech park/mall/gate)."""
    return bool(line1 and _SELF_LOCATING_PLACE_RE.search(line1))


def extract_pincode_candidate(text: str | None, ext: ExtractionResult) -> str | None:
    """Extract raw 5-7 digit pincode candidate from extraction result or raw text."""
    if ext.pincode_raw:
        digits = re.sub(r"\D", "", ext.pincode_raw)
        if 5 <= len(digits) <= 7:
            return digits
    if text:
        matches = _PIN_5_TO_7_RE.findall(text)
        if matches:
            return matches[-1]
    return None


def handle_address_step(
    ctx: FSMContext,
    *,
    ext: ExtractionResult,
    pending: dict[str, Any],
    meta: dict[str, Any],
    tokens: dict[str, str],
    cand_pin: str | None,
    cand_date: date | None,
    cand_slot: str | None,
    pincode_info: PincodeCheckInfo | None,
    today: date,
) -> FSMDecision:
    """Evaluate 3-step pincode + flexible Indian address gate + worst-case escalation."""
    from app.agent.fsm import FSMDecision

    lang = ctx.active_language
    landmark_reprompts = ctx.landmark_reprompts
    address_reprompts = int(meta.get("address_reprompts") or 0)

    pending["type"] = "address"
    if ext.address_line1:
        pending["line1"] = ext.address_line1.strip()
    if ext.landmark:
        pending["landmark"] = ext.landmark.strip()
    if ext.city:
        pending["city"] = ext.city.strip()
    elif ctx.known_city and not pending.get("city"):
        pending["city"] = ctx.known_city
    if cand_slot:
        pending["slot"] = cand_slot
    if cand_date is not None:
        dv = validate_reattempt_date(cand_date, today=today)
        if dv.is_valid:
            pending["date"] = dv.suggested_date.isoformat()

    # Step 1: Validate pincode (5/7-digit typo vs 6-digit serviceability check)
    if cand_pin is not None:
        if len(cand_pin) != 6 or cand_pin.startswith("0"):
            return FSMDecision(
                next_fsm_state="COLLECTING_ADDRESS",
                next_status="open",
                pending_action=pending,
                address_meta=meta,
                landmark_reprompts=landmark_reprompts,
                reply_text=render_invalid_pincode(lang, cand_pin),
                event_type="PINCODE_INVALID_FORMAT",
            )
        if pincode_info is not None and pincode_info.pincode == cand_pin:
            if not (pincode_info.valid and pincode_info.serviceable):
                pending.pop("pincode", None)
                return FSMDecision(
                    next_fsm_state="COLLECTING_ADDRESS",
                    next_status="open",
                    pending_action=pending,
                    address_meta=meta,
                    landmark_reprompts=landmark_reprompts,
                    reply_text=render_unserviceable_pincode(lang, cand_pin),
                    event_type="PINCODE_UNSERVICEABLE",
                )
            pending["pincode"] = cand_pin
            if pincode_info.city:
                pending["city"] = pincode_info.city
        else:
            pending["pincode"] = cand_pin

    # Step 2: Flexible deliverable line1 check + worst-case ESCALATED_HUMAN (0 TMS writes!)
    detok_line1 = detokenize_units(str(pending.get("line1") or ""), tokens)
    if not is_deliverable_line1(detok_line1, ctx.known_city):
        pending.pop("line1", None)
        if address_reprompts < 1:
            meta["address_reprompts"] = address_reprompts + 1
            return FSMDecision(
                next_fsm_state="COLLECTING_ADDRESS",
                next_status="open",
                pending_action=pending,
                address_meta=meta,
                landmark_reprompts=landmark_reprompts,
                reply_text=render_ask_specific_address(lang),
                event_type="ADDRESS_REPROMPT",
            )
        return FSMDecision(
            next_fsm_state="ESCALATED_HUMAN",
            next_status="escalated",
            pending_action=pending,
            address_meta=meta,
            landmark_reprompts=landmark_reprompts,
            reply_text=render_vague_address_escalation(lang, ctx.escalation_phone),
            outcome_action="escalated_vague_address",
            event_type="ESCALATED_VAGUE_ADDRESS",
        )

    # Step 3: Missing 6-digit pincode?
    if not pending.get("pincode"):
        return FSMDecision(
            next_fsm_state="COLLECTING_ADDRESS",
            next_status="open",
            pending_action=pending,
            address_meta=meta,
            landmark_reprompts=landmark_reprompts,
            reply_text=render_ask_pincode(lang),
            event_type="PINCODE_MISSING",
        )

    # Step 4: Self-locating place landmark auto-fill OR 1-reprompt landmark cap
    if not pending.get("landmark"):
        if is_self_locating_place(detok_line1):
            pending["landmark"] = detok_line1[:60]
        elif landmark_reprompts < 1:
            return FSMDecision(
                next_fsm_state="COLLECTING_ADDRESS",
                next_status="open",
                pending_action=pending,
                address_meta=meta,
                landmark_reprompts=landmark_reprompts + 1,
                reply_text=render_ask_landmark(lang),
                event_type="LANDMARK_REPROMPT",
            )
        else:
            pending["landmark"] = "Main road / locality center"

    # Step 5: Echo detokenized address & landmark for explicit confirmation
    detok_landmark = detokenize_units(str(pending["landmark"]), tokens)
    echo_pending = {**pending, "line1": detok_line1, "landmark": detok_landmark}
    return FSMDecision(
        next_fsm_state="AWAITING_CONFIRMATION",
        next_status="open",
        pending_action=pending,
        address_meta=meta,
        landmark_reprompts=landmark_reprompts,
        reply_text=render_confirmation_echo(lang=lang, action_type="address", pending=echo_pending),
        event_type="AWAITING_CONFIRMATION",
    )
