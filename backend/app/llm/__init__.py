"""Multi-provider LLM adapter: Sarvam + Gemini with failover, budget pools & Resend alerts."""

from app.llm.base import (
    ExtractionResult,
    IntentName,
    LLMBudgetExceededError,
    LLMCreditExhaustedError,
    LLMError,
    LLMProvider,
    LLMProviderError,
    UsageStats,
    estimate_cost_inr,
    extract_json_object,
)
from app.llm.gemini import GeminiProvider
from app.llm.router import CreditStatus, LLMRouter
from app.llm.sarvam import SarvamProvider

__all__ = [
    "CreditStatus",
    "ExtractionResult",
    "GeminiProvider",
    "IntentName",
    "LLMBudgetExceededError",
    "LLMCreditExhaustedError",
    "LLMError",
    "LLMProvider",
    "LLMProviderError",
    "LLMRouter",
    "SarvamProvider",
    "UsageStats",
    "estimate_cost_inr",
    "extract_json_object",
]
