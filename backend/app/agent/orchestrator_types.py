# ruff: noqa: E501
"""Shared result dataclasses, extraction system prompt, and pure-confirm regex for Orchestrator."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

EXTRACTION_SYSTEM_PROMPT = """You are a structured intent and slot extractor for an Indian e-commerce delivery NDR chat assistant.
Return ONLY a valid JSON object matching this exact schema:
{
  "intent": "provide_slot|provide_address|switch_prepaid|confirm_yes|confirm_no_or_correct|refuse_order|uncertain_order|opt_out|abuse|ask_discount_or_refund|off_topic|unclear",
  "detected_language": "en|hinglish|hi|ta",
  "date_offset": null or integer (0=today, 1=tomorrow, 2=day after, 3=+3),
  "explicit_date": null or "YYYY-MM-DD",
  "slot": null or "morning|afternoon|evening",
  "address_line1": null or string (preserve any [UNIT_1] tokens verbatim),
  "landmark": null or string,
  "city": null or string,
  "pincode_raw": null or string (keep 5-7 digits as written),
  "wants_prepaid": boolean,
  "is_abusive": boolean,
  "is_opt_out": boolean,
  "wants_discount_or_refund": boolean,
  "confidence": float 0.0 to 1.0
}
Intent disambiguation rules:
- switch_prepaid (wants_prepaid=true): customer asks to pay online, via UPI, card, or payment link instead of COD cash (even if phrased as a question in Hindi/Tamil/Hinglish). NEVER label online payment requests as ask_discount_or_refund.
- ask_discount_or_refund (wants_discount_or_refund=true): ONLY when customer requests a discount, cashback, fee waiver, compensation, or refund.
- abuse (is_abusive=true): customer insults/berates the company or agents or tells them to stop harassing without giving any delivery instruction. Do NOT mark mild frustration that includes a delivery date/slot/address as abuse.
- refuse_order: customer explicitly wants to cancel, return, or rejects an order they never placed.
Never invent data. Never promise discounts or refunds. Preserve Latin street/landmark/brand names verbatim."""

# Pure unambiguous confirmation fast-path (skips LLM Call #1 in AWAITING_CONFIRMATION -> ₹0 cost)
PURE_CONFIRM_YES_RE = re.compile(
    r"^(?:"
    r"yes|yep|yeah|correct|confirm|confirmed|ok|okay|sure|fine|go\s+ahead|"
    r"yes[\s,!.]*(?:correct|please|confirm|confirmed|ok|okay|go\s+ahead|that'?s\s+(?:right|correct))|"
    r"haan|haa|ha|sahi|sahi\s+hai|theek\s+hai|thik\s+hai|kar\s+do|kardo|"
    r"haan[\s,!.]*(?:sahi\s+hai|theek\s+hai|thik\s+hai|kar\s+do|kardo|ok|confirm)|"
    r"हाँ|हां|हाँ[\s,!।]*(?:सही\s+है|ठीक\s+है|कर\s+दें|कन्फर्म)|"
    r"ஆம்|சரி|ஆம்[\s,!.]*(?:சரி|உறுதி)"
    r")[\s!.,।]*$",
    re.IGNORECASE,
)


@dataclass
class StartResult:
    """Result of `Orchestrator.start_conversation(...)`."""

    conversation_id: uuid.UUID
    messages: list[dict[str, str]]
    already_existed: bool = False
    opted_out: bool = False


@dataclass
class TurnResult:
    """Result of `Orchestrator.handle_customer_message(...)`."""

    conversation_id: uuid.UUID
    messages: list[dict[str, str]]
    fsm_state: str
    status: str
    outcome_action: str | None = None
    tms_actions_committed: list[str] = field(default_factory=list)


@dataclass
class ReminderResult:
    """Result of `Orchestrator.send_reminder_or_escalate(...)`."""

    conversation_id: uuid.UUID
    action: str  # "reminder_sent" | "escalated" | "skipped"
    messages: list[dict[str, str]] = field(default_factory=list)


def utc_now() -> datetime:
    return datetime.now(UTC)


def parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
