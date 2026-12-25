"""Pure dataclasses and commit-payload builders for the deterministic Hybrid FSM."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from app.agent.dates import parse_relative_date_and_slot
from app.agent.language import Language
from app.llm.base import ExtractionResult
from app.safety.pii import detokenize_units


@dataclass
class FSMContext:
    """Immutable snapshot of conversation state fed into `step_fsm()`."""

    fsm_state: str
    status: str
    reason_code: str
    brand: str
    payment_mode: str
    allowed_actions: list[str]
    escalation_phone: str
    active_language: Language
    known_city: str | None
    pending_action: dict[str, Any]
    address_meta: dict[str, Any]
    landmark_reprompts: int
    today: date


@dataclass
class FSMDecision:
    """Pure output of `step_fsm()` applied by `Orchestrator`."""

    next_fsm_state: str
    next_status: str
    pending_action: dict[str, Any]
    address_meta: dict[str, Any]
    landmark_reprompts: int
    reply_text: str
    commit_actions: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    outcome_action: str | None = None
    event_type: str | None = None


def resolve_candidate_date(
    ext: ExtractionResult,
    raw_text: str,
    today: date,
) -> tuple[date | None, str | None]:
    """Resolve explicit ISO date, relative offset, or multilingual relative date & slot."""
    rel = parse_relative_date_and_slot(raw_text, today=today)
    slot = ext.slot or rel.slot

    if ext.explicit_date:
        try:
            return date.fromisoformat(ext.explicit_date), slot
        except ValueError:
            pass
    if ext.date_offset is not None:
        return today + timedelta(days=ext.date_offset), slot
    if rel.resolved_date is not None:
        return rel.resolved_date, slot
    return None, slot


def build_commit_actions(
    pending: dict[str, Any],
    tokens: dict[str, str],
) -> tuple[list[tuple[str, dict[str, Any]]], str]:
    """Construct detokenized TMS write payload(s) for a confirmed `pending_action`."""
    action_type = pending.get("type")
    if action_type == "address":
        addr_payload = {
            "line1": detokenize_units(str(pending["line1"]), tokens),
            "landmark": detokenize_units(str(pending["landmark"]), tokens),
            "city": str(pending.get("city") or ""),
            "pincode": str(pending["pincode"]),
        }
        actions: list[tuple[str, dict[str, Any]]] = [("address", addr_payload)]
        if pending.get("date") and pending.get("slot"):
            actions.append(
                (
                    "reattempt",
                    {
                        "date": str(pending["date"]),
                        "slot": str(pending["slot"]),
                        "note": "Rescheduled after address update",
                    },
                )
            )
        return actions, "address_update"

    if action_type == "reattempt":
        return (
            [
                (
                    "reattempt",
                    {
                        "date": str(pending["date"]),
                        "slot": str(pending["slot"]),
                        "note": "Customer confirmed reattempt slot",
                    },
                )
            ],
            "reattempt",
        )

    if action_type == "payment-mode":
        return [("payment-mode", {"mode": "prepaid"})], "prepaid"

    return [("rto", {"reason": "customer_confirmed_refusal"})], "rto"
