"""Typed application settings with Neon asyncpg URL normalization and secret redaction."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_BACKEND_ROOT = Path(__file__).resolve().parents[1]


def normalize_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize a database URL for async SQLAlchemy engines (asyncpg / aiosqlite).

    Neon connection strings copied from the dashboard often use `postgresql://` and
    libpq-style query params (`sslmode=require`, `channel_binding=require`) which
    `asyncpg.connect()` rejects. This strips those params into `connect_args` cleanly.
    """
    url = raw_url.strip()
    if url.startswith("sqlite"):
        return url, {}

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlsplit(url)
    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)

    connect_args: dict[str, Any] = {}
    filtered_pairs: list[tuple[str, str]] = []
    ssl_value: str | None = None

    for key, value in query_pairs:
        lower_key = key.lower()
        if lower_key in ("sslmode", "ssl"):
            ssl_value = value.lower()
            continue
        if lower_key == "channel_binding":
            # Not supported by asyncpg as a keyword argument.
            continue
        filtered_pairs.append((key, value))

    if ssl_value in {"require", "verify-ca", "verify-full", "prefer", "true", "1"}:
        connect_args["ssl"] = "require"
    elif ssl_value in {"disable", "false", "0"}:
        connect_args["ssl"] = False
    elif (parsed.hostname or "").lower().endswith(".neon.tech"):
        connect_args["ssl"] = "require"

    clean_query = urlencode(filtered_pairs)
    normalized_url = urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, clean_query, parsed.fragment)
    )
    return normalized_url, connect_args


class Settings(BaseSettings):
    """Application settings loaded from `.env` and environment variables.

    All secret fields use `SecretStr` so they are automatically redacted in repr/logs.
    """

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", _BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Database
    database_url: SecretStr = SecretStr("sqlite+aiosqlite:///./local_dev.db")

    # Dellivery Mock TMS Sandbox
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: SecretStr = SecretStr("")

    # LLM Multi-Provider Adapter
    primary_llm: Literal["sarvam", "gemini"] = "sarvam"
    fallback_llm: Literal["sarvam", "gemini"] = "gemini"

    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_base_url: str = "https://api.sarvam.ai/v1"
    sarvam_model: str = "sarvam-105b-conversations"

    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"

    # Feature Flags & Security
    enable_eval_endpoints: bool = True
    enable_simulator: bool = True
    internal_tick_secret: SecretStr = SecretStr("")
    allowed_origins: str = "http://localhost:5173"

    # Security Layer, Budget Shield & Email Alerts
    app_secret_key: SecretStr = SecretStr("")
    resend_api_key: SecretStr = SecretStr("")
    alert_email_to: str = ""

    sim_daily_budget_inr: float = 3.0
    eval_daily_budget_inr: float = 25.0

    rate_limit_sim_rpm: int = 10
    rate_limit_ops_rpm: int = 20
    rate_limit_eval_rpm: int = 60
    max_chat_message_chars: int = 2000

    captcha_enabled: bool = False
    turnstile_site_key: str = ""
    turnstile_secret_key: SecretStr = SecretStr("")

    # Domain & Runtime Defaults
    default_timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"
    environment: str = "development"

    @property
    def async_database_url(self) -> str:
        normalized, _ = normalize_database_url(self.database_url.get_secret_value())
        return normalized

    @property
    def db_connect_args(self) -> dict[str, Any]:
        _, connect_args = normalize_database_url(self.database_url.get_secret_value())
        return connect_args

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings singleton."""
    return Settings()
