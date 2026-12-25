"""Multi-provider LLMRouter with auto-failover, IST daily budget pools, and email alerts."""

from __future__ import annotations

import logging
import uuid
from decimal import Decimal
from typing import Any, Literal

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.dates import today_ist
from app.config import Settings, get_settings
from app.db.models import LLMUsageLog
from app.llm.alerts import CreditAlertSender, CreditStatus, ist_day_start_utc
from app.llm.base import (
    ExtractionResult,
    LLMBudgetExceededError,
    LLMCreditExhaustedError,
    LLMProvider,
    LLMProviderError,
    UsageStats,
)
from app.llm.gemini import GeminiProvider
from app.llm.sarvam import SarvamProvider
from app.safety.pii import scrub_text_pii

logger = logging.getLogger(__name__)

__all__ = ["CreditStatus", "LLMRouter"]


class LLMRouter:
    """Unified multi-provider LLM router with PII scrubbing, failover, budget shield & alerts."""

    def __init__(
        self,
        *,
        primary: LLMProvider,
        fallback: LLMProvider | None = None,
        sim_daily_budget_inr: float = 3.0,
        eval_daily_budget_inr: float = 25.0,
        resend_api_key: str = "",
        alert_email_to: str = "",
        alert_http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.primary = primary
        self.fallback = (
            fallback if (fallback and fallback.provider_name != primary.provider_name) else None
        )
        self.sim_daily_budget_inr = Decimal(str(sim_daily_budget_inr))
        self.eval_daily_budget_inr = Decimal(str(eval_daily_budget_inr))
        self.credit_status = CreditStatus(
            primary_provider=primary.provider_name,
            fallback_provider=self.fallback.provider_name if self.fallback else None,
        )
        self._alerts = CreditAlertSender(
            credit_status=self.credit_status,
            resend_api_key=resend_api_key,
            alert_email_to=alert_email_to,
            http_client=alert_http_client,
        )

    @classmethod
    def from_settings(
        cls,
        settings: Settings | None = None,
        *,
        sarvam_client: httpx.AsyncClient | None = None,
        gemini_client: httpx.AsyncClient | None = None,
        alert_http_client: httpx.AsyncClient | None = None,
    ) -> LLMRouter:
        """Build `LLMRouter` driven by `PRIMARY_LLM` and `FALLBACK_LLM` env vars."""
        cfg = settings or get_settings()
        providers: dict[str, LLMProvider] = {
            "sarvam": SarvamProvider(
                api_key=cfg.sarvam_api_key.get_secret_value(),
                base_url=cfg.sarvam_base_url,
                model=cfg.sarvam_model,
                http_client=sarvam_client,
            ),
            "gemini": GeminiProvider(
                api_key=cfg.gemini_api_key.get_secret_value(),
                model=cfg.gemini_model,
                http_client=gemini_client,
            ),
        }
        primary = providers[cfg.primary_llm]
        fallback = providers.get(cfg.fallback_llm)
        if fallback is primary:
            fallback = None
        return cls(
            primary=primary,
            fallback=fallback,
            sim_daily_budget_inr=cfg.sim_daily_budget_inr,
            eval_daily_budget_inr=cfg.eval_daily_budget_inr,
            resend_api_key=cfg.resend_api_key.get_secret_value(),
            alert_email_to=cfg.alert_email_to,
            alert_http_client=alert_http_client,
        )

    def get_credit_status(self) -> dict[str, Any]:
        return self.credit_status.to_dict()

    async def get_today_pool_spend_inr(
        self,
        session: AsyncSession | None,
        *,
        provider: str,
        is_eval: bool,
    ) -> Decimal:
        """Query today's IST spend in `llm_usage_logs` for a specific provider and traffic pool."""
        if session is None:
            return Decimal("0")
        stmt = select(func.coalesce(func.sum(LLMUsageLog.cost_inr), 0)).where(
            LLMUsageLog.provider == provider,
            LLMUsageLog.is_eval.is_(is_eval),
            LLMUsageLog.created_at >= ist_day_start_utc(),
        )
        raw_total = (await session.execute(stmt)).scalar_one_or_none()
        return Decimal(str(raw_total or 0))

    async def _record_usage(
        self,
        session: AsyncSession | None,
        *,
        conversation_id: uuid.UUID | None,
        usage: UsageStats,
        is_eval: bool,
    ) -> None:
        if session is None:
            return
        session.add(
            LLMUsageLog(
                conversation_id=conversation_id,
                provider=usage.provider,
                model=usage.model,
                prompt_tokens=usage.prompt_tokens,
                cached_tokens=usage.cached_tokens,
                completion_tokens=usage.completion_tokens,
                cost_inr=usage.cost_inr,
                latency_ms=usage.latency_ms,
                is_eval=is_eval,
            )
        )
        await session.flush()

    async def _run_with_failover(
        self,
        mode: Literal["extract", "draft_reply"],
        *,
        system_prompt: str,
        user_prompt: str,
        session: AsyncSession | None,
        conversation_id: uuid.UUID | None,
        is_eval: bool,
    ) -> tuple[Any, UsageStats]:
        safe_system = scrub_text_pii(system_prompt)
        safe_user = scrub_text_pii(user_prompt)

        today_str = today_ist().isoformat()
        if (
            self.credit_status.primary_credit_exhausted
            and self.credit_status.primary_exhausted_on_ist_date != today_str
        ):
            self.credit_status.primary_credit_exhausted = False
            self.credit_status.primary_exhausted_on_ist_date = None

        skip_primary = (
            self.credit_status.primary_credit_exhausted or not self.primary.is_configured()
        )
        budget_tripped_reason: str | None = None

        if not skip_primary:
            pool_cap = self.eval_daily_budget_inr if is_eval else self.sim_daily_budget_inr
            spent_today = await self.get_today_pool_spend_inr(
                session, provider=self.primary.provider_name, is_eval=is_eval
            )
            if spent_today >= pool_cap:
                skip_primary = True
                pool_name = "eval" if is_eval else "simulator"
                budget_tripped_reason = f"{pool_name}_budget_cap"
                if is_eval:
                    self.credit_status.eval_budget_tripped = True
                else:
                    self.credit_status.sim_budget_tripped = True
                fb = self.fallback.provider_name if self.fallback else "none"
                await self._alerts.notify(
                    alert_key=budget_tripped_reason,
                    subject=f"[Dellivery NDR] Daily {pool_name} LLM budget reached (₹{pool_cap})",
                    body_text=(
                        f"Your {self.primary.provider_name} {pool_name} pool hit ₹{spent_today} "
                        f"(daily cap ₹{pool_cap} IST). Routing to fallback ({fb}) automatically."
                    ),
                )

        async def _invoke(provider: LLMProvider) -> tuple[Any, UsageStats]:
            if mode == "extract":
                return await provider.extract(safe_system, safe_user)
            return await provider.draft_reply(safe_system, safe_user)

        primary_error: Exception | None = None
        if not skip_primary:
            try:
                result, usage = await _invoke(self.primary)
                await self._record_usage(
                    session, conversation_id=conversation_id, usage=usage, is_eval=is_eval
                )
                return result, usage
            except LLMCreditExhaustedError as exc:
                primary_error = exc
                self.credit_status.primary_credit_exhausted = True
                self.credit_status.primary_exhausted_on_ist_date = today_str
                fb = self.fallback.provider_name if self.fallback else "none"
                primary_upper = self.primary.provider_name.upper()
                await self._alerts.notify(
                    alert_key="primary_credit_exhausted",
                    subject=f"[Dellivery NDR] {primary_upper} credits exhausted!",
                    body_text=(
                        f"Primary LLM ({self.primary.provider_name}/{self.primary.model_name}) "
                        f"returned credit/quota exhaustion ({scrub_text_pii(str(exc))}).\n"
                        f"Automatic failover to {fb} is active so your live demo stays online."
                    ),
                )
            except LLMProviderError as exc:
                primary_error = exc
                logger.warning(
                    "Primary LLM %s failed: %s",
                    self.primary.provider_name,
                    scrub_text_pii(str(exc)),
                )

        if self.fallback is not None and self.fallback.is_configured():
            try:
                result, usage = await _invoke(self.fallback)
                await self._record_usage(
                    session, conversation_id=conversation_id, usage=usage, is_eval=is_eval
                )
                return result, usage
            except (LLMCreditExhaustedError, LLMProviderError) as fallback_exc:
                if budget_tripped_reason is not None:
                    raise LLMBudgetExceededError(
                        "Daily demo AI budget reached and fallback unavailable; "
                        "resets at midnight IST."
                    ) from fallback_exc
                raise LLMProviderError(
                    f"Both primary and fallback failed: {scrub_text_pii(str(fallback_exc))}"
                ) from fallback_exc

        if budget_tripped_reason is not None:
            raise LLMBudgetExceededError("Daily demo AI budget reached; resets at midnight IST.")
        if primary_error is not None:
            raise primary_error
        raise LLMProviderError("No configured LLM provider is available.")

    async def extract(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        session: AsyncSession | None = None,
        conversation_id: uuid.UUID | None = None,
        is_eval: bool = False,
    ) -> tuple[ExtractionResult, UsageStats]:
        return await self._run_with_failover(
            "extract",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            session=session,
            conversation_id=conversation_id,
            is_eval=is_eval,
        )

    async def draft_reply(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        session: AsyncSession | None = None,
        conversation_id: uuid.UUID | None = None,
        is_eval: bool = False,
    ) -> tuple[str, UsageStats]:
        return await self._run_with_failover(
            "draft_reply",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            session=session,
            conversation_id=conversation_id,
            is_eval=is_eval,
        )
