"""Typed TMS error hierarchy, secret/PII scrubbing, and RFC 7231 Retry-After parsing."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

ALLOWED_WRITE_ACTIONS = frozenset({"reattempt", "address", "payment-mode", "rto", "opt-out"})

_BEARER_RE = re.compile(r"(Bearer\s+)[^\s,;\"']+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(?:tms|sk|pk)_[A-Za-z0-9_\-]{6,}\b")
_IN_PHONE_RE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")


def scrub_secrets(text: str) -> str:
    """Redact Bearer tokens, API keys, and 10-digit Indian phone numbers from error/log strings."""
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", text)
    cleaned = _API_KEY_RE.sub("[KEY_REDACTED]", cleaned)
    cleaned = _IN_PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    return cleaned


def parse_retry_after(
    header_value: str | None,
    *,
    now: datetime | None = None,
) -> float | None:
    """Parse an HTTP `Retry-After` header supporting both delta-seconds and HTTP-date."""
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None

    try:
        return max(0.0, float(raw))
    except ValueError:
        pass

    try:
        target_dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None

    if target_dt.tzinfo is None:
        target_dt = target_dt.replace(tzinfo=UTC)

    current_utc = now.astimezone(UTC) if now is not None else datetime.now(UTC)
    return max(0.0, (target_dt.astimezone(UTC) - current_utc).total_seconds())


class TMSError(Exception):
    """Base exception for TMS failures (always scrubbed of secrets and PII)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.safe_message = scrub_secrets(message)
        super().__init__(self.safe_message)


class TMSClientError(TMSError):
    """Permanent non-retryable 4xx error (e.g. 422 SUNDAY, 404, 401)."""


class TMSConflictError(TMSError):
    """HTTP 409 Conflict — outbox must reconcile via GET /v1/shipments/{awb}."""


class TMSAmbiguousOutcomeError(TMSError):
    """Write outcome unknown (timeout, dropped response, or exhausted 5xx) — must reconcile."""


class TMSRetryExhaustedError(TMSError):
    """Read request exhausted retry attempts or time budget."""


def extract_error_details(response: httpx.Response) -> tuple[str | None, str]:
    """Safely parse TMS error JSON without leaking headers or raw payloads."""
    try:
        body = response.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                code = str(err.get("code")) if err.get("code") is not None else None
                msg = str(err.get("message") or response.reason_phrase or "TMS error")
                return code, scrub_secrets(msg)
            if "detail" in body:
                return None, scrub_secrets(str(body["detail"]))
    except ValueError:
        pass
    snippet = (response.text or response.reason_phrase or "TMS error")[:200]
    return None, scrub_secrets(snippet)
