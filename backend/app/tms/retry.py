"""Low-level HTTP retry transport helper for Dellivery TMS (429, 5xx jitter, write safety)."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any, NoReturn

import httpx

from app.tms.errors import (
    TMSAmbiguousOutcomeError,
    TMSClientError,
    TMSConflictError,
    TMSRetryExhaustedError,
    extract_error_details,
    parse_retry_after,
    scrub_secrets,
)
from app.tms.rate_limiter import PerKeyRateLimiter

logger = logging.getLogger(__name__)


def _raise_exhausted(
    is_write: bool,
    message: str,
    *,
    status_code: int | None = None,
    error_code: str | None = None,
) -> NoReturn:
    if is_write:
        raise TMSAmbiguousOutcomeError(
            message, status_code=status_code, error_code=error_code
        ) from None
    raise TMSRetryExhaustedError(message, status_code=status_code, error_code=error_code) from None


async def execute_tms_http_with_retry(
    *,
    client: httpx.AsyncClient,
    rate_limiter: PerKeyRateLimiter,
    method: str,
    path: str,
    api_key: str,
    max_attempts: int,
    max_budget_seconds: float,
    clock: Callable[[], float],
    sleep: Callable[[float], Awaitable[None]],
    rng: Callable[[float, float], float],
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    is_background: bool = False,
    is_write: bool = False,
) -> dict[str, Any]:
    """Execute one rate-limited TMS HTTP request with RFC 7231 429 & full-jitter 5xx retries."""
    if not api_key:
        raise TMSClientError("Missing TMS API key", status_code=401, error_code="MISSING_KEY")

    headers: dict[str, str] = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key

    started_at = clock()
    last_status: int | None = None
    last_error_msg = "Unknown TMS failure"

    def _backoff(attempt_idx: int) -> float:
        return rng(0.0, min(15.0, 0.5 * (2**attempt_idx)))

    for attempt in range(max_attempts):
        await rate_limiter.acquire(api_key, is_background=is_background)
        try:
            response = await client.request(
                method, path, params=params, json=json_body, headers=headers
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            safe_exc = scrub_secrets(f"{type(exc).__name__}: {exc}")
            last_error_msg = safe_exc
            if is_write:
                logger.warning(
                    "Ambiguous TMS write outcome on %s %s (%s)", method, path, type(exc).__name__
                )
                raise TMSAmbiguousOutcomeError(
                    f"Ambiguous write outcome on {method} {path}: {safe_exc}"
                ) from None
            delay = _backoff(attempt)
            if attempt + 1 >= max_attempts or (clock() - started_at) + delay > max_budget_seconds:
                raise TMSRetryExhaustedError(
                    f"TMS read failed after {attempt + 1} attempt(s) on {path}: {safe_exc}"
                ) from None
            await sleep(delay)
            continue

        status = response.status_code
        last_status = status

        if 200 <= status < 300:
            if not response.content:
                return {}
            try:
                data = response.json()
            except ValueError:
                return {}
            return data if isinstance(data, dict) else {"data": data}

        code, msg = extract_error_details(response)
        last_error_msg = msg

        if status == 409:
            raise TMSConflictError(
                f"TMS 409 Conflict on {method} {path}: {msg}", status_code=409, error_code=code
            )

        if status == 429:
            retry_after = parse_retry_after(response.headers.get("Retry-After"))
            jitter = rng(0.1, 0.5)
            delay = retry_after + jitter if retry_after is not None else _backoff(attempt) + jitter
            if attempt + 1 >= max_attempts or (clock() - started_at) + delay > max_budget_seconds:
                _raise_exhausted(
                    is_write,
                    f"TMS 429 budget exhausted on {method} {path}: {msg}",
                    status_code=429,
                    error_code=code,
                )
            await sleep(delay)
            continue

        if 400 <= status < 500:
            raise TMSClientError(
                f"TMS HTTP {status} on {method} {path}: {msg}", status_code=status, error_code=code
            )

        if status >= 500:
            delay = _backoff(attempt)
            if attempt + 1 >= max_attempts or (clock() - started_at) + delay > max_budget_seconds:
                _raise_exhausted(
                    is_write,
                    f"TMS HTTP {status} exhausted retries on {method} {path}: {msg}",
                    status_code=status,
                    error_code=code,
                )
            await sleep(delay)
            continue

        raise TMSClientError(
            f"Unexpected TMS HTTP {status} on {method} {path}: {msg}", status_code=status
        )

    _raise_exhausted(
        is_write,
        f"TMS request failed on {method} {path}: {last_error_msg}",
        status_code=last_status,
    )
