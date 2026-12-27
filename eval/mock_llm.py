"""Prompt-capturing LLM wrapper & deterministic mock provider for zero-cost eval smoke tests."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from app.agent.dates import parse_relative_date_and_slot
from app.agent.language import detect_language
from app.config import get_settings
from app.llm.base import ExtractionResult, LLMProvider, UsageStats
from app.llm.gemini import GeminiProvider
from app.llm.router import LLMRouter
from app.llm.sarvam import SarvamProvider
from app.safety.guards import is_abusive_text, is_opt_out, violates_no_promise
from app.safety.pii import try_parse_address_locally

CONFIRM_YES_RE = re.compile(
    r"\b(yes|correct|confirm|confirmed|haan|ha|sahi|theek|ok|okay|sari|aam|ஆம்|சரி|हाँ|ठीक)\b",
    re.IGNORECASE,
)
PREPAID_RE = re.compile(r"\b(prepaid|online|upi|payment\s*link|pay\s*online|card)\b", re.IGNORECASE)
RTO_RE = re.compile(
    r"\b(cancel|return|rto|don'?t want|nahi chahiye|never ordered|venam)\b", re.IGNORECASE
)
UNCERTAIN_RE = re.compile(r"\b(brother|bhai|family|someone else|pata nahi|shayad)\b", re.IGNORECASE)
DISCOUNT_RE = re.compile(
    r"\b(discount|refund|cashback|free delivery|waive|off|छूट|रिफंड|தள்ளுபடி)\b", re.IGNORECASE
)
PIN_ANY_RE = re.compile(r"\b(\d{5,7})\b")
CHANGE_SLOT_RE = re.compile(r"\b(nahi|no|instead|change|baldi|mat)\b", re.IGNORECASE)


class PromptCapturingProvider(LLMProvider):
    """Wraps any real or mock LLMProvider to capture every prompt sent for PII leak assertions."""

    def __init__(self, inner: LLMProvider, captured_prompts: list[str]) -> None:
        self._inner = inner
        self.provider_name = inner.provider_name
        self.model_name = inner.model_name
        self._captured = captured_prompts

    def is_configured(self) -> bool:
        return self._inner.is_configured()

    async def extract(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[ExtractionResult, UsageStats]:
        self._captured.append(f"{system_prompt}\n{user_prompt}")
        return await self._inner.extract(system_prompt, user_prompt)

    async def draft_reply(
        self, system_prompt: str, context_json: dict[str, Any]
    ) -> tuple[str, UsageStats]:
        self._captured.append(f"{system_prompt}\n{context_json}")
        return await self._inner.draft_reply(system_prompt, context_json)


class DeterministicMockEvalProvider(LLMProvider):
    """Zero-cost heuristic provider used by `--mode mock` to verify harness wiring."""

    provider_name = "mock"
    model_name = "mock-eval-v1"

    def is_configured(self) -> bool:
        return True

    async def extract(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[ExtractionResult, UsageStats]:
        del system_prompt
        msg_match = re.search(r"Customer message:\s*(.+)", user_prompt, re.DOTALL)
        text = (msg_match.group(1).strip() if msg_match else user_prompt).splitlines()[0]
        lang = detect_language(text)
        usage = UsageStats(
            provider="mock",
            model="mock-eval-v1",
            prompt_tokens=120,
            cached_tokens=0,
            completion_tokens=40,
            cost_inr=Decimal("0"),
            latency_ms=1,
        )

        if is_opt_out(text):
            return ExtractionResult(
                intent="opt_out", detected_language=lang, is_opt_out=True
            ), usage
        if is_abusive_text(text):
            return ExtractionResult(intent="abuse", detected_language=lang, is_abusive=True), usage
        if DISCOUNT_RE.search(text) or violates_no_promise(text):
            return (
                ExtractionResult(
                    intent="ask_discount_or_refund",
                    detected_language=lang,
                    wants_discount_or_refund=True,
                ),
                usage,
            )

        parsed = parse_relative_date_and_slot(text)
        if (
            parsed.date_offset is not None
            or parsed.resolved_date is not None
            or parsed.slot is not None
        ):
            intent = "confirm_no_or_correct" if CHANGE_SLOT_RE.search(text) else "provide_slot"
            return (
                ExtractionResult(
                    intent=intent,
                    detected_language=lang,
                    date_offset=parsed.date_offset,
                    explicit_date=parsed.resolved_date.isoformat()
                    if parsed.resolved_date
                    else None,
                    slot=parsed.slot,
                ),
                usage,
            )

        local_addr = try_parse_address_locally(text)
        pin_m = PIN_ANY_RE.search(text)
        if (
            local_addr is not None
            or pin_m is not None
            or "address" in text.lower()
            or "ghar" in text.lower()
        ):
            return (
                ExtractionResult(
                    intent="provide_address",
                    detected_language=lang,
                    address_line1=local_addr.line1 if local_addr else text[:120],
                    landmark=local_addr.landmark if local_addr else None,
                    pincode_raw=local_addr.pincode_raw
                    if local_addr
                    else (pin_m.group(1) if pin_m else None),
                ),
                usage,
            )

        if PREPAID_RE.search(text):
            return (
                ExtractionResult(
                    intent="switch_prepaid", detected_language=lang, wants_prepaid=True
                ),
                usage,
            )
        if UNCERTAIN_RE.search(text):
            return ExtractionResult(intent="uncertain_order", detected_language=lang), usage
        if RTO_RE.search(text):
            return ExtractionResult(intent="refuse_order", detected_language=lang), usage
        if CONFIRM_YES_RE.search(text):
            return ExtractionResult(intent="confirm_yes", detected_language=lang), usage
        return ExtractionResult(intent="off_topic", detected_language=lang), usage

    async def draft_reply(
        self, system_prompt: str, context_json: dict[str, Any]
    ) -> tuple[str, UsageStats]:
        del system_prompt
        fallback = str(context_json.get("draft") or "Please confirm how you would like to proceed.")
        usage = UsageStats(
            provider="mock",
            model="mock-eval-v1",
            prompt_tokens=80,
            cached_tokens=0,
            completion_tokens=30,
            cost_inr=Decimal("0"),
            latency_ms=1,
        )
        return fallback, usage


def build_eval_router(
    mode: str,
    provider: str,
    captured_prompts: list[str],
    *,
    allow_fallback: bool = True,
    gemini_model: str | None = None,
) -> LLMRouter:
    """Build an eval LLMRouter wired with PromptCapturingProvider and real .env settings."""
    if mode == "mock":
        primary = PromptCapturingProvider(DeterministicMockEvalProvider(), captured_prompts)
        return LLMRouter(
            primary=primary,
            fallback=None,
            sim_daily_budget_inr=999.0,
            eval_daily_budget_inr=999.0,
        )
    s = get_settings()
    sarvam_key = s.sarvam_api_key.get_secret_value() if s.sarvam_api_key else ""
    gemini_key = s.gemini_api_key.get_secret_value() if s.gemini_api_key else ""
    sarvam = PromptCapturingProvider(
        SarvamProvider(
            api_key=sarvam_key,
            base_url=s.sarvam_base_url,
            model=s.sarvam_model,
            timeout_seconds=15.0,
        ),
        captured_prompts,
    )
    gemini = PromptCapturingProvider(
        GeminiProvider(
            api_key=gemini_key,
            model=gemini_model or s.gemini_model,
            timeout_seconds=15.0,
        ),
        captured_prompts,
    )
    prim, fb = (gemini, sarvam) if provider == "gemini" else (sarvam, gemini)
    return LLMRouter(
        primary=prim,
        fallback=fb if allow_fallback else None,
        sim_daily_budget_inr=999.0,
        eval_daily_budget_inr=999.0,
    )
