"""Resilient async HTTP client for the Dellivery Mock TMS API.

Handles:
- Per-key rate limiting (interactive 26 RPM vs background 20 RPM)
- 429 Too Many Requests with RFC 7231 Retry-After (integer seconds OR HTTP-date) + jitter
- 5xx & read-path transient network errors with full-jitter exponential backoff (budget <= 25s)
- Immediate non-retryable errors on 4xx (e.g. 422 SUNDAY, 404, 401)
- Explicit 409 Conflict & ambiguous write-timeout exceptions for crash-safe outbox reconciliation
- 10-minute in-memory TTL cache for GET /v1/pincodes/{pincode}
- Zero secret/PII leakage in exceptions and logs
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.config import get_settings
from app.tms.rate_limiter import PerKeyRateLimiter

logger = logging.getLogger(__name__)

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

    # Format 1: integer or decimal delta-seconds (e.g. "5")
    try:
        return max(0.0, float(raw))
    except ValueError:
        pass

    # Format 2: RFC 7231 HTTP-date (e.g. "Fri, 25 Dec 2026 08:00:05 GMT")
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


def _extract_error_details(response: httpx.Response) -> tuple[str | None, str]:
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


class TMSClient:
    """Async resilient client for the Dellivery Mock TMS sandbox API."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        rate_limiter: PerKeyRateLimiter | None = None,
        http_client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        max_attempts: int = 5,
        max_budget_seconds: float = 25.0,
        pincode_ttl_seconds: float = 600.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self.base_url = (base_url or get_settings().tms_base_url).rstrip("/")
        self.rate_limiter = rate_limiter or PerKeyRateLimiter(clock=clock, sleep=sleep)
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(10.0, connect=5.0),
            transport=transport,
        )
        self._max_attempts = max_attempts
        self._max_budget_seconds = max_budget_seconds
        self._pincode_ttl_seconds = pincode_ttl_seconds
        self._clock = clock
        self._sleep = sleep
        self._rng = rng
        # Maps pincode -> (expires_at_monotonic, response_dict)
        self._pincode_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    async def __aenter__(self) -> TMSClient:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def clear_pincode_cache(self) -> None:
        self._pincode_cache.clear()

    def _compute_5xx_backoff(self, attempt_index: int) -> float:
        """Full-jitter exponential backoff: uniform(0, min(15.0, 0.5 * 2**attempt))."""
        cap = min(15.0, 0.5 * (2**attempt_index))
        return self._rng(0.0, cap)

    async def _request_with_retry(
        self,
        method: str,
        path: str,
        *,
        api_key: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        is_background: bool = False,
        is_write: bool = False,
    ) -> dict[str, Any]:
        if not api_key:
            raise TMSClientError("Missing TMS API key", status_code=401, error_code="MISSING_KEY")

        headers: dict[str, str] = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key

        started_at = self._clock()
        last_status: int | None = None
        last_error_msg = "Unknown TMS failure"

        for attempt in range(self._max_attempts):
            await self.rate_limiter.acquire(api_key, is_background=is_background)

            try:
                response = await self._client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=headers,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                safe_exc = scrub_secrets(f"{type(exc).__name__}: {exc}")
                last_error_msg = safe_exc

                # CRITICAL SAFETY RULE: On a POST write, a timeout or dropped connection means
                # the TMS may have ALREADY committed the mutation before dropping the response.
                # Surface TMSAmbiguousOutcomeError immediately so the outbox marks UNKNOWN_OUTCOME
                # and reconciles via GET /v1/shipments/{awb} before ever retrying!
                if is_write:
                    logger.warning(
                        "Ambiguous TMS write outcome on %s %s (%s); handing off to reconciler",
                        method,
                        path,
                        type(exc).__name__,
                    )
                    raise TMSAmbiguousOutcomeError(
                        f"Ambiguous write outcome on {method} {path}: {safe_exc}"
                    ) from None

                # For GET reads, retry with full-jitter backoff within budget.
                delay = self._compute_5xx_backoff(attempt)
                elapsed = self._clock() - started_at
                if attempt + 1 >= self._max_attempts or elapsed + delay > self._max_budget_seconds:
                    raise TMSRetryExhaustedError(
                        f"TMS read failed after {attempt + 1} attempt(s) on {path}: {safe_exc}"
                    ) from None

                logger.warning(
                    "Transient TMS read error (%s) on %s; retrying in %.2fs (attempt %d/%d)",
                    type(exc).__name__,
                    path,
                    delay,
                    attempt + 1,
                    self._max_attempts,
                )
                await self._sleep(delay)
                continue

            status = response.status_code
            last_status = status

            # 2xx Success
            if 200 <= status < 300:
                if not response.content:
                    return {}
                try:
                    data = response.json()
                except ValueError:
                    return {}
                return data if isinstance(data, dict) else {"data": data}

            # 409 Conflict -> outbox reconciliation path
            if status == 409:
                code, msg = _extract_error_details(response)
                raise TMSConflictError(
                    f"TMS 409 Conflict on {method} {path}: {msg}",
                    status_code=409,
                    error_code=code,
                )

            # 429 Too Many Requests -> parse Retry-After (seconds or HTTP-date) + jitter
            if status == 429:
                code, msg = _extract_error_details(response)
                last_error_msg = msg
                retry_after = parse_retry_after(response.headers.get("Retry-After"))
                jitter = self._rng(0.1, 0.5)
                delay = (
                    retry_after + jitter
                    if retry_after is not None
                    else self._compute_5xx_backoff(attempt) + jitter
                )
                elapsed = self._clock() - started_at
                if attempt + 1 >= self._max_attempts or elapsed + delay > self._max_budget_seconds:
                    if is_write:
                        raise TMSAmbiguousOutcomeError(
                            f"TMS 429 budget exhausted on {method} {path}: {msg}",
                            status_code=429,
                            error_code=code,
                        )
                    raise TMSRetryExhaustedError(
                        f"TMS 429 budget exhausted on {method} {path}: {msg}",
                        status_code=429,
                        error_code=code,
                    )

                logger.warning(
                    "TMS 429 on %s %s (Retry-After=%s); sleeping %.2fs (attempt %d/%d)",
                    method,
                    path,
                    response.headers.get("Retry-After"),
                    delay,
                    attempt + 1,
                    self._max_attempts,
                )
                await self._sleep(delay)
                continue

            # Other 4xx (e.g. 422 SUNDAY, 404, 401, 400) -> Permanent error, NEVER retry!
            if 400 <= status < 500:
                code, msg = _extract_error_details(response)
                raise TMSClientError(
                    f"TMS HTTP {status} on {method} {path}: {msg}",
                    status_code=status,
                    error_code=code,
                )

            # 5xx Server Error -> full-jitter exponential backoff within budget
            if status >= 500:
                code, msg = _extract_error_details(response)
                last_error_msg = msg
                delay = self._compute_5xx_backoff(attempt)
                elapsed = self._clock() - started_at
                if attempt + 1 >= self._max_attempts or elapsed + delay > self._max_budget_seconds:
                    if is_write:
                        raise TMSAmbiguousOutcomeError(
                            f"TMS HTTP {status} exhausted retries on {method} {path}: {msg}",
                            status_code=status,
                            error_code=code,
                        )
                    raise TMSRetryExhaustedError(
                        f"TMS HTTP {status} exhausted retries on {method} {path}: {msg}",
                        status_code=status,
                        error_code=code,
                    )

                logger.warning(
                    "TMS HTTP %d on %s %s; backing off %.2fs (attempt %d/%d)",
                    status,
                    method,
                    path,
                    delay,
                    attempt + 1,
                    self._max_attempts,
                )
                await self._sleep(delay)
                continue

            # Unexpected status code (e.g. 3xx without redirect)
            _, msg = _extract_error_details(response)
            raise TMSClientError(
                f"Unexpected TMS HTTP {status} on {method} {path}: {msg}",
                status_code=status,
            )

        # Defensive fallback if loop terminates unexpectedly
        if is_write:
            raise TMSAmbiguousOutcomeError(
                f"TMS write failed on {method} {path}: {last_error_msg}",
                status_code=last_status,
            )
        raise TMSRetryExhaustedError(
            f"TMS read failed on {method} {path}: {last_error_msg}",
            status_code=last_status,
        )

    async def list_open_ndrs(
        self,
        api_key: str,
        *,
        status: str = "open",
        per_page: int = 50,
        max_pages: int = 200,
        is_background: bool = False,
    ) -> list[dict[str, Any]]:
        """Paginate `GET /v1/ndr?status=open&page={p}&per_page=50` until `next_page` is null."""
        results: list[dict[str, Any]] = []
        page: int | None = 1
        pages_fetched = 0

        while page is not None and pages_fetched < max_pages:
            body = await self._request_with_retry(
                "GET",
                "/v1/ndr",
                api_key=api_key,
                params={"status": status, "page": page, "per_page": per_page},
                is_background=is_background,
                is_write=False,
            )
            page_items = body.get("data", [])
            if isinstance(page_items, list):
                results.extend(page_items)

            pages_fetched += 1
            next_page = body.get("next_page")
            if next_page is None or next_page == page:
                break
            page = int(next_page)

        return results

    async def get_ndr_by_awb(
        self,
        api_key: str,
        awb: str,
        *,
        status: str | None = "open",
        is_background: bool = False,
    ) -> dict[str, Any] | None:
        """Fetch the NDR event for a specific AWB via `GET /v1/ndr?awb={awb}`."""
        params: dict[str, Any] = {"awb": awb}
        if status is not None:
            params["status"] = status
        body = await self._request_with_retry(
            "GET",
            "/v1/ndr",
            api_key=api_key,
            params=params,
            is_background=is_background,
            is_write=False,
        )
        items = body.get("data", [])
        if isinstance(items, list) and items:
            return items[0]
        return None

    async def get_shipment(
        self,
        api_key: str,
        awb: str,
        *,
        is_background: bool = False,
    ) -> dict[str, Any]:
        """Fetch current shipment state & timeline via `GET /v1/shipments/{awb}`."""
        return await self._request_with_retry(
            "GET",
            f"/v1/shipments/{awb}",
            api_key=api_key,
            is_background=is_background,
            is_write=False,
        )

    async def check_pincode(
        self,
        api_key: str,
        pincode: str,
        *,
        is_background: bool = False,
    ) -> dict[str, Any]:
        """Check pincode serviceability via `GET /v1/pincodes/{pincode}` with 10-min TTL cache."""
        clean_pin = pincode.strip()
        now = self._clock()
        cached = self._pincode_cache.get(clean_pin)
        if cached is not None:
            expires_at, cached_payload = cached
            if now < expires_at:
                return dict(cached_payload)
            self._pincode_cache.pop(clean_pin, None)

        payload = await self._request_with_retry(
            "GET",
            f"/v1/pincodes/{clean_pin}",
            api_key=api_key,
            is_background=is_background,
            is_write=False,
        )
        self._pincode_cache[clean_pin] = (now + self._pincode_ttl_seconds, dict(payload))
        return payload

    async def post_action(
        self,
        api_key: str,
        awb: str,
        action: str,
        payload: dict[str, Any],
        idempotency_key: str,
        *,
        is_background: bool = False,
    ) -> dict[str, Any]:
        """Execute an idempotent shipment mutation `POST /v1/shipments/{awb}/{action}`."""
        if action not in ALLOWED_WRITE_ACTIONS:
            raise ValueError(
                f"Unsupported TMS action {action!r}; must be one of {sorted(ALLOWED_WRITE_ACTIONS)}"
            )
        return await self._request_with_retry(
            "POST",
            f"/v1/shipments/{awb}/{action}",
            api_key=api_key,
            json_body=payload,
            idempotency_key=idempotency_key,
            is_background=is_background,
            is_write=True,
        )

    async def create_sandbox_ndr(
        self,
        api_key: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        """Create a fresh sandbox NDR via `POST /v1/sandbox/ndr` for live demos & tests."""
        return await self._request_with_retry(
            "POST",
            "/v1/sandbox/ndr",
            api_key=api_key,
            json_body=body,
            is_background=False,
            is_write=False,
        )
