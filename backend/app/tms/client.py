"""Resilient async HTTP client facade for the Dellivery Mock TMS API."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from app.config import get_settings
from app.tms.errors import (
    ALLOWED_WRITE_ACTIONS,
    TMSAmbiguousOutcomeError,
    TMSClientError,
    TMSConflictError,
    TMSError,
    TMSRetryExhaustedError,
    parse_retry_after,
    scrub_secrets,
)
from app.tms.rate_limiter import PerKeyRateLimiter
from app.tms.retry import execute_tms_http_with_retry

__all__ = [
    "ALLOWED_WRITE_ACTIONS",
    "TMSAmbiguousOutcomeError",
    "TMSClient",
    "TMSClientError",
    "TMSConflictError",
    "TMSError",
    "TMSRetryExhaustedError",
    "parse_retry_after",
    "scrub_secrets",
]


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

    async def _request(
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
        return await execute_tms_http_with_retry(
            client=self._client,
            rate_limiter=self.rate_limiter,
            method=method,
            path=path,
            api_key=api_key,
            max_attempts=self._max_attempts,
            max_budget_seconds=self._max_budget_seconds,
            clock=self._clock,
            sleep=self._sleep,
            rng=self._rng,
            params=params,
            json_body=json_body,
            idempotency_key=idempotency_key,
            is_background=is_background,
            is_write=is_write,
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
            body = await self._request(
                "GET",
                "/v1/ndr",
                api_key=api_key,
                params={"status": status, "page": page, "per_page": per_page},
                is_background=is_background,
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
        params: dict[str, Any] = {"awb": awb}
        if status is not None:
            params["status"] = status
        body = await self._request(
            "GET", "/v1/ndr", api_key=api_key, params=params, is_background=is_background
        )
        items = body.get("data", [])
        return items[0] if isinstance(items, list) and items else None

    async def get_shipment(
        self,
        api_key: str,
        awb: str,
        *,
        is_background: bool = False,
    ) -> dict[str, Any]:
        return await self._request(
            "GET", f"/v1/shipments/{awb}", api_key=api_key, is_background=is_background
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
        payload = await self._request(
            "GET", f"/v1/pincodes/{clean_pin}", api_key=api_key, is_background=is_background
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
        if action not in ALLOWED_WRITE_ACTIONS:
            raise ValueError(
                f"Unsupported TMS action {action!r}; must be one of {sorted(ALLOWED_WRITE_ACTIONS)}"
            )
        return await self._request(
            "POST",
            f"/v1/shipments/{awb}/{action}",
            api_key=api_key,
            json_body=payload,
            idempotency_key=idempotency_key,
            is_background=is_background,
            is_write=True,
        )

    async def create_sandbox_ndr(self, api_key: str, body: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/v1/sandbox/ndr", api_key=api_key, json_body=body)
