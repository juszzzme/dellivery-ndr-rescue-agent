"""Zero-login API security facade: LRU rate limits, headers middleware, captcha & scrubbed 500s."""

from __future__ import annotations

import logging
import math
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.schemas import VerifyCaptchaRequest, VerifyCaptchaResponse
from app.api.security_crypto import (
    SIM_SESSION_MAX_TURNS,
    SIM_SESSION_TTL_SECONDS,
    SimSessionManager,
    decrypt_eval_key,
    encrypt_eval_key,
    resolve_fernet_key,
    scrub_error_text,
    validate_security_startup,
    verify_turnstile_token,
)
from app.config import Settings

logger = logging.getLogger(__name__)

RateBucketName = Literal["sim", "ops", "eval"]

__all__ = [
    "PerIPRateLimiter",
    "RateBucketName",
    "SIM_SESSION_MAX_TURNS",
    "SIM_SESSION_TTL_SECONDS",
    "SecurityHeadersMiddleware",
    "SimSessionManager",
    "decrypt_eval_key",
    "encrypt_eval_key",
    "extract_client_ip",
    "rate_limit_dependency",
    "require_sim_session",
    "resolve_fernet_key",
    "scrub_error_text",
    "scrubbed_exception_handler",
    "security_headers_for_path",
    "security_router",
    "validate_security_startup",
    "verify_turnstile_token",
]


def extract_client_ip(request: Request) -> str:
    """Extract proxy-appended client IP (rightmost X-Forwarded-For, immune to left spoofing)."""
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        parts = [part.strip() for part in xff.split(",") if part.strip()]
        if parts:
            return parts[-1]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class PerIPRateLimiter:
    """Memory-bounded LRU token bucket keyed by (bucket_name, client_ip)."""

    def __init__(
        self,
        *,
        rpm_by_bucket: dict[str, int],
        burst_by_bucket: dict[str, int] | None = None,
        max_clients: int = 4096,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._rpm = dict(rpm_by_bucket)
        self._burst = dict(burst_by_bucket or {"sim": 3, "ops": 5, "eval": 15})
        self._max_clients = max(1, max_clients)
        self._clock = clock
        self._buckets: OrderedDict[tuple[str, str], tuple[float, float]] = OrderedDict()

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        max_clients: int = 4096,
        clock: Callable[[], float] = time.monotonic,
    ) -> PerIPRateLimiter:
        return cls(
            rpm_by_bucket={
                "sim": settings.rate_limit_sim_rpm,
                "ops": settings.rate_limit_ops_rpm,
                "eval": settings.rate_limit_eval_rpm,
            },
            burst_by_bucket={"sim": 3, "ops": 5, "eval": 15},
            max_clients=max_clients,
            clock=clock,
        )

    def allow(self, bucket: str, client_ip: str) -> tuple[bool, float]:
        rpm = max(1, self._rpm.get(bucket, 20))
        capacity = float(max(1, self._burst.get(bucket, 5)))
        rate_per_sec = rpm / 60.0
        now = self._clock()
        key = (bucket, client_ip)

        if key in self._buckets:
            tokens, last_ts = self._buckets[key]
            self._buckets.move_to_end(key)
            tokens = min(capacity, tokens + max(0.0, now - last_ts) * rate_per_sec)
        else:
            if len(self._buckets) >= self._max_clients:
                self._buckets.popitem(last=False)
            tokens = capacity

        if tokens >= 1.0:
            self._buckets[key] = (tokens - 1.0, now)
            return True, 0.0

        self._buckets[key] = (tokens, now)
        wait_seconds = (1.0 - tokens) / rate_per_sec
        return False, wait_seconds


def rate_limit_dependency(bucket: RateBucketName) -> Callable[[Request], None]:
    """Create a FastAPI dependency enforcing the named per-IP rate-limit bucket."""

    def _check(request: Request) -> None:
        limiter: PerIPRateLimiter = request.app.state.rate_limiter
        allowed, wait_seconds = limiter.allow(bucket, extract_client_ip(request))
        if not allowed:
            retry_after = str(max(1, math.ceil(wait_seconds)))
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": retry_after},
            )

    return _check


def require_sim_session(request: Request) -> None:
    """Enforce `X-Sim-Session` on public simulator routes when `CAPTCHA_ENABLED=true`."""
    settings: Settings = request.app.state.settings
    if not settings.captcha_enabled:
        return
    manager: SimSessionManager = request.app.state.sim_sessions
    manager.verify_and_consume(request.headers.get("x-sim-session"), settings)


security_router = APIRouter(tags=["security"])


@security_router.post(
    "/api/simulator/verify-captcha",
    response_model=VerifyCaptchaResponse,
    dependencies=[Depends(rate_limit_dependency("sim"))],
)
async def verify_captcha(
    req: VerifyCaptchaRequest,
    request: Request,
) -> VerifyCaptchaResponse:
    settings: Settings = request.app.state.settings
    http_client: httpx.AsyncClient | None = getattr(
        request.app.state, "turnstile_http_client", None
    )
    ok = await verify_turnstile_token(
        req.token,
        client_ip=extract_client_ip(request),
        settings=settings,
        http_client=http_client,
    )
    if not ok:
        raise HTTPException(status_code=403, detail="Captcha verification failed")
    manager: SimSessionManager = request.app.state.sim_sessions
    return VerifyCaptchaResponse(
        session_token=manager.issue_token(settings),
        expires_in_seconds=manager.ttl_seconds,
        max_turns=manager.max_turns,
        captcha_enabled=settings.captcha_enabled,
    )


def security_headers_for_path(path: str) -> dict[str, str]:
    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }
    if path.startswith("/api/"):
        headers["Cache-Control"] = "no-store"
    return headers


class SecurityHeadersMiddleware:
    """Pure ASGI middleware attaching strict security headers to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        extra_headers = [
            (k.lower().encode("latin-1"), v.encode("latin-1"))
            for k, v in security_headers_for_path(scope.get("path", "")).items()
        ]

        async def _send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                existing = {name.lower() for name, _ in raw_headers}
                for name, value in extra_headers:
                    if name not in existing:
                        raw_headers.append((name, value))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, _send_with_headers)


async def scrubbed_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch unhandled exceptions, log scrubbed details, and return a zero-leak HTTP 500."""
    logger.error(
        "Unhandled %s on %s %s: %s",
        type(exc).__name__,
        request.method,
        request.url.path,
        scrub_error_text(str(exc)),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
        headers=security_headers_for_path(request.url.path),
    )
