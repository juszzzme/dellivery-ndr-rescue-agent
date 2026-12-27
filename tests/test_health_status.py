"""Verify DB-free /healthz and ad-blocker-safe /api/status parity."""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.main import create_app


@pytest.mark.asyncio
async def test_healthz_and_api_status_are_db_free_and_identical() -> None:
    app = create_app(settings=Settings(captcha_enabled=True))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_health = await client.get("/healthz")
        r_status = await client.get("/api/status")

    assert r_health.status_code == 200
    assert r_status.status_code == 200
    assert r_status.json() == r_health.json() == {
        "status": "ok",
        "version": "1.0.0",
        "captcha_enabled": True,
    }
