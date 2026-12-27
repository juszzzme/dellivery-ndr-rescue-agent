"""Shared LLM interfaces, strict Pydantic extraction schema, pricing, and typed errors."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.agent.language import Language

IntentName = Literal[
    "provide_slot",
    "provide_address",
    "switch_prepaid",
    "confirm_yes",
    "confirm_no_or_correct",
    "refuse_order",
    "uncertain_order",
    "opt_out",
    "abuse",
    "ask_discount_or_refund",
    "off_topic",
    "unclear",
]


class ExtractionResult(BaseModel):
    """Strict structured intent/slot output from LLM Call #1 (PRD §7.2).

    Note: `pincode_raw` intentionally accepts 5-7 digit strings (not `^\\d{6}$`) so
    5-digit typos like `"41102"` parse cleanly and let the deterministic FSM ask for 6 digits.
    """

    intent: IntentName = "unclear"
    detected_language: Language = "en"
    date_offset: int | None = None
    explicit_date: str | None = None
    slot: Literal["morning", "afternoon", "evening"] | None = None
    address_line1: str | None = None
    landmark: str | None = None
    city: str | None = None
    pincode_raw: str | None = None
    wants_prepaid: bool = False
    is_abusive: bool = False
    is_opt_out: bool = False
    wants_discount_or_refund: bool = False
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


@dataclass(frozen=True)
class UsageStats:
    """Token counts, INR cost, and latency captured for `llm_usage_logs`."""

    provider: str
    model: str
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    cost_inr: Decimal
    latency_ms: int


class LLMError(Exception):
    """Base error for LLM provider failures."""


class LLMCreditExhaustedError(LLMError):
    """Raised when a provider returns HTTP 402 or quota/credit exhaustion."""


class LLMBudgetExceededError(LLMError):
    """Raised when daily INR budget cap is tripped and no fallback provider is available."""


class LLMProviderError(LLMError):
    """Raised on transient timeout, 429, 5xx, missing key, or unrepairable JSON."""


# Verified INR per 1,000,000 tokens for transparent cost tracking.
# Sarvam: ₹1 = 1 credit (ex-GST); `sarvam-105b-conversations` = ₹10/1M input, ₹25/1M output.
# Gemini Flash-Lite: ~₹8.5/1M input, ₹34/1M output (cached input ~25% of input rate).
_PRICING_PER_MILLION_INR: dict[str, tuple[Decimal, Decimal]] = {
    "sarvam-105b-conversations": (Decimal("10.0"), Decimal("25.0")),
    "sarvam-m": (Decimal("10.0"), Decimal("25.0")),
    "gemini-3.1-flash-lite": (Decimal("8.5"), Decimal("34.0")),
    "gemini-3.5-flash-lite": (Decimal("8.5"), Decimal("34.0")),
    "gemini-3.6-flash": (Decimal("15.0"), Decimal("60.0")),
    "gemini-3.8-flash": (Decimal("20.0"), Decimal("80.0")),
    "gemini-2.5-flash-lite": (Decimal("8.5"), Decimal("34.0")),
}
_DEFAULT_PROVIDER_RATES: dict[str, tuple[Decimal, Decimal]] = {
    "sarvam": (Decimal("10.0"), Decimal("25.0")),
    "gemini": (Decimal("10.0"), Decimal("40.0")),
}
_ONE_MILLION = Decimal("1000000")
_QUANT = Decimal("0.000001")

_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)

_CREDIT_EXHAUSTED_HINTS = (
    "insufficient credit",
    "insufficient balance",
    "insufficient_quota",
    "out of credits",
    "credit exhausted",
    "credits exhausted",
    "quota exceeded",
    "payment required",
    "billing hard limit",
)


def is_credit_exhausted_response(status_code: int, body_text: str) -> bool:
    """Detect whether an HTTP error represents exhausted credits/quota vs a normal transient 429."""
    if status_code == 402:
        return True
    if status_code in (403, 429):
        lowered = (body_text or "").lower()
        return any(hint in lowered for hint in _CREDIT_EXHAUSTED_HINTS)
    return False


def estimate_cost_inr(
    provider: str,
    model: str,
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
) -> Decimal:
    """Estimate call cost in INR rounded to 6 decimal places (`Numeric(10, 6)`)."""
    in_rate, out_rate = _PRICING_PER_MILLION_INR.get(
        model,
        _DEFAULT_PROVIDER_RATES.get(provider, (Decimal("20.0"), Decimal("60.0"))),
    )
    safe_cached = min(max(cached_tokens, 0), max(prompt_tokens, 0))
    uncached_prompt = max(prompt_tokens - safe_cached, 0)
    cached_rate = in_rate * Decimal("0.25")

    total = (
        (Decimal(uncached_prompt) * in_rate)
        + (Decimal(safe_cached) * cached_rate)
        + (Decimal(max(completion_tokens, 0)) * out_rate)
    ) / _ONE_MILLION
    return total.quantize(_QUANT)


def strip_think_blocks(text: str) -> str:
    """Remove any stray `<think>...</think>` reasoning blocks defensively."""
    return _THINK_BLOCK_RE.sub("", text or "").strip()


def extract_json_object(raw_text: str) -> str:
    """Extract a clean JSON object string from raw LLM output (handles markdown fences/prose)."""
    cleaned = strip_think_blocks(raw_text)
    fence_match = _CODE_FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class LLMProvider(ABC):
    """Unified async LLM provider interface for Sarvam and Gemini."""

    provider_name: str
    model_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if this provider has a non-empty API key configured."""

    @abstractmethod
    async def extract(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[ExtractionResult, UsageStats]:
        """Run bounded Call #1 structured extraction returning validated `ExtractionResult`."""

    @abstractmethod
    async def draft_reply(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, UsageStats]:
        """Run bounded Call #2 empathetic reply drafting returning plain text."""
