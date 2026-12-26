"""Crypto & session primitives: Fernet eval-key custody, Turnstile & HMAC X-Sim-Session."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import secrets
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from app.config import Settings
from app.safety.pii import scrub_text_pii
from app.tms.errors import scrub_secrets

logger = logging.getLogger(__name__)

SIM_SESSION_TTL_SECONDS = 1800
SIM_SESSION_MAX_TURNS = 30
_TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
_DB_URL_RE = re.compile(r"(?:postgres(?:ql)?(?:\+\w+)?|redis|mysql)://[^\s\"'<>]+", re.IGNORECASE)

_ephemeral_dev_key: bytes | None = None


def scrub_error_text(text: str) -> str:
    """Scrub DB URLs, Bearer tokens, API keys, and 10-digit phones before logging."""
    cleaned = _DB_URL_RE.sub("[DB_URL_REDACTED]", text or "")
    return scrub_secrets(scrub_text_pii(cleaned))


def resolve_fernet_key(settings: Settings) -> bytes:
    """Return a valid 32-byte urlsafe-base64 Fernet key derived from `APP_SECRET_KEY`."""
    global _ephemeral_dev_key
    raw = settings.app_secret_key.get_secret_value().strip()
    if not raw:
        if settings.environment.lower() == "production":
            raise RuntimeError("APP_SECRET_KEY must be configured in production")
        if _ephemeral_dev_key is None:
            _ephemeral_dev_key = Fernet.generate_key()
            logger.warning(
                "APP_SECRET_KEY unset in %s; using ephemeral Fernet key",
                settings.environment,
            )
        return _ephemeral_dev_key

    raw_bytes = raw.encode("utf-8")
    try:
        Fernet(raw_bytes)
        return raw_bytes
    except ValueError:
        return base64.urlsafe_b64encode(hashlib.sha256(raw_bytes).digest())


def validate_security_startup(settings: Settings) -> None:
    """Fail fast on startup if required production security secrets are missing."""
    resolve_fernet_key(settings)


def encrypt_eval_key(raw_key: str, settings: Settings) -> str:
    """Encrypt an evaluator's `tms_api_key` with Fernet authenticated encryption."""
    cleaned = (raw_key or "").strip()
    if not cleaned:
        raise ValueError("Cannot encrypt an empty tms_api_key")
    fernet = Fernet(resolve_fernet_key(settings))
    return fernet.encrypt(cleaned.encode("utf-8")).decode("ascii")


def decrypt_eval_key(token: str, settings: Settings) -> str:
    """Decrypt a stored Fernet token in memory; raises ValueError on tampering or bad key."""
    if not token:
        raise ValueError("Missing encrypted eval key")
    fernet = Fernet(resolve_fernet_key(settings))
    try:
        return fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Invalid or tampered encrypted eval key") from exc


class SimSessionManager:
    """Issues and verifies HMAC-signed `X-Sim-Session` tokens (30m TTL, <=30 turns)."""

    def __init__(
        self,
        *,
        ttl_seconds: int = SIM_SESSION_TTL_SECONDS,
        max_turns: int = SIM_SESSION_MAX_TURNS,
        max_sessions: int = 4096,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_turns = max_turns
        self._max_sessions = max(1, max_sessions)
        self._clock = clock
        self._turns: OrderedDict[str, int] = OrderedDict()

    def issue_token(self, settings: Settings) -> str:
        session_id = secrets.token_hex(12)
        exp = int(self._clock()) + self.ttl_seconds
        payload = f"{session_id}.{exp}"
        sig = hmac.new(
            resolve_fernet_key(settings), payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        return f"{payload}.{sig}"

    def verify_and_consume(self, token: str | None, settings: Settings) -> str:
        if not token:
            raise HTTPException(status_code=401, detail="Missing X-Sim-Session token")
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise HTTPException(status_code=401, detail="Invalid X-Sim-Session token")
        session_id, exp_str, provided_sig = parts
        try:
            exp = int(exp_str)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail="Invalid X-Sim-Session expiry") from exc

        payload = f"{session_id}.{exp_str}"
        expected_sig = hmac.new(
            resolve_fernet_key(settings), payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise HTTPException(status_code=401, detail="Invalid X-Sim-Session signature")
        if int(self._clock()) >= exp:
            raise HTTPException(status_code=401, detail="Expired X-Sim-Session token")

        used = self._turns.get(session_id, 0)
        if used >= self.max_turns:
            raise HTTPException(
                status_code=429,
                detail="Simulator session turn limit reached; please re-verify captcha",
            )
        if session_id in self._turns:
            self._turns.move_to_end(session_id)
        elif len(self._turns) >= self._max_sessions:
            self._turns.popitem(last=False)
        self._turns[session_id] = used + 1
        return session_id


async def verify_turnstile_token(
    token: str,
    *,
    client_ip: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> bool:
    """Verify a Cloudflare Turnstile response token (bypassed when `captcha_enabled=False`)."""
    if not settings.captcha_enabled:
        return True
    cleaned = token.strip()
    secret = settings.turnstile_secret_key.get_secret_value().strip()
    if not cleaned or not secret:
        return False

    payload = {"secret": secret, "response": cleaned, "remoteip": client_ip}
    try:
        if http_client is not None:
            resp = await http_client.post(_TURNSTILE_VERIFY_URL, data=payload, timeout=5.0)
        else:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(_TURNSTILE_VERIFY_URL, data=payload)
        if resp.status_code != 200:
            return False
        data: dict[str, Any] = resp.json()
        return bool(data.get("success"))
    except (httpx.HTTPError, ValueError):
        return False
