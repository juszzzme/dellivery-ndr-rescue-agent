"""LLM credit/budget status tracking and 1/day deduplicated Resend email alerts."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.agent.dates import IST, today_ist
from app.safety.pii import scrub_text_pii

logger = logging.getLogger(__name__)
_RESEND_EMAILS_URL = "https://api.resend.com/emails"


@dataclass
class CreditStatus:
    """In-memory snapshot surfaced in `GET /api/metrics` so Ops knows when credits/caps trip."""

    primary_provider: str
    fallback_provider: str | None
    primary_credit_exhausted: bool = False
    primary_exhausted_on_ist_date: str | None = None
    sim_budget_tripped: bool = False
    eval_budget_tripped: bool = False
    last_alert_reason: str | None = None
    last_alert_at_ist: str | None = None

    def to_dict(self) -> dict[str, Any]:
        active = (
            self.fallback_provider
            if (self.primary_credit_exhausted and self.fallback_provider)
            else self.primary_provider
        )
        return {
            "primary_provider": self.primary_provider,
            "fallback_provider": self.fallback_provider,
            "active_provider": active,
            "primary_credit_exhausted": self.primary_credit_exhausted,
            "sim_budget_tripped": self.sim_budget_tripped,
            "eval_budget_tripped": self.eval_budget_tripped,
            "last_alert_reason": self.last_alert_reason,
            "last_alert_at_ist": self.last_alert_at_ist,
        }


def ist_day_start_utc(now: datetime | None = None) -> datetime:
    """Return today's `00:00:00 IST` converted to UTC for `llm_usage_logs.created_at` queries."""
    if now is None:
        current_ist = datetime.now(IST)
    elif now.tzinfo is None:
        current_ist = now.replace(tzinfo=IST)
    else:
        current_ist = now.astimezone(IST)
    midnight_ist = datetime(current_ist.year, current_ist.month, current_ist.day, tzinfo=IST)
    return midnight_ist.astimezone(UTC)


class CreditAlertSender:
    """Sends at most 1 non-blocking Resend alert email per IST calendar day per alert_key."""

    def __init__(
        self,
        *,
        credit_status: CreditStatus,
        resend_api_key: str = "",
        alert_email_to: str = "",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._credit_status = credit_status
        self._resend_api_key = (resend_api_key or "").strip()
        self._alert_email_to = (alert_email_to or "").strip()
        self._http_client = http_client
        self._sent_by_day: set[tuple[str, str]] = set()

    async def notify(self, *, alert_key: str, subject: str, body_text: str) -> bool:
        today_str = today_ist().isoformat()
        self._credit_status.last_alert_reason = alert_key
        self._credit_status.last_alert_at_ist = datetime.now(IST).isoformat(timespec="seconds")

        dedupe_key = (today_str, alert_key)
        if dedupe_key in self._sent_by_day:
            return False
        self._sent_by_day.add(dedupe_key)

        logger.warning("LLM budget/credit alert triggered: %s", alert_key)
        if not self._resend_api_key or not self._alert_email_to:
            return False

        headers = {
            "Authorization": f"Bearer {self._resend_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "from": "Dellivery NDR Alerts <onboarding@resend.dev>",
            "to": [self._alert_email_to],
            "subject": subject,
            "text": body_text,
        }
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    _RESEND_EMAILS_URL, headers=headers, json=payload, timeout=5.0
                )
            else:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(_RESEND_EMAILS_URL, headers=headers, json=payload)
            if resp.status_code >= 400:
                logger.warning("Resend alert email returned HTTP %s", resp.status_code)
                return False
            return True
        except httpx.HTTPError as exc:
            logger.warning("Resend alert email failed: %s", scrub_text_pii(str(exc)))
            return False
