"""Zero-Login API Security Layer pytest suite: DB-free /healthz, 429, 422, 403, 401, 503 & 500."""

from __future__ import annotations

import logging
import uuid

import httpx
import pytest
from chaos_tms_proxy import ChaosTMSProxy
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_eval_api_parity import ParityStubLLM, _make_ndr

from app.agent.orchestrator import Orchestrator
from app.api.security import (
    PerIPRateLimiter,
    SimSessionManager,
    decrypt_eval_key,
    encrypt_eval_key,
    validate_security_startup,
)
from app.config import Settings, normalize_database_url
from app.db import Base, BrandConfig, Conversation, build_async_engine
from app.llm.router import LLMRouter
from app.main import create_app
from app.tms.client import TMSClient
from app.tms.rate_limiter import PerKeyRateLimiter, tenant_hash_for_key


class _PoisonDBFactory:
    def __call__(self):
        raise AssertionError("DB MUST NOT be touched by /healthz!")


@pytest.mark.asyncio
async def test_healthz_db_free_and_security_headers() -> None:
    cfg = Settings(
        app_secret_key=SecretStr("sec-test-key"),
        captcha_enabled=True,
        environment="development",
    )
    app = create_app(cfg, session_factory=_PoisonDBFactory())  # type: ignore[arg-type]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        r = await client.get("/healthz")
        assert r.status_code == 200
        assert r.json() == {"status": "ok", "version": "1.0.0", "captcha_enabled": True}
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"


@pytest.mark.asyncio
async def test_token_bomb_2001_chars_rejected_422_on_all_chat_routes() -> None:
    engine = build_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    cfg = Settings(
        app_secret_key=SecretStr("sec-test-key"),
        tms_api_key=SecretStr("tms_key_1"),
        captcha_enabled=False,
    )
    app = create_app(cfg, session_factory=factory)
    bomb = "X" * 2001
    fake_id = str(uuid.uuid4())

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            for path in (
                f"/api/eval/conversations/{fake_id}/messages",
                f"/api/conversations/{fake_id}/simulate-customer",
                f"/api/conversations/{fake_id}/agent-message",
            ):
                resp = await client.post(path, json={"text": bomb})
                assert resp.status_code == 422, f"{path} failed to block token bomb"
                assert resp.headers["cache-control"] == "no-store"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_per_ip_rate_limit_429_rightmost_xff_and_lru_eviction() -> None:
    # 1. Unit-verify LRU cap bounds memory strictly
    limiter = PerIPRateLimiter(
        rpm_by_bucket={"sim": 10}, burst_by_bucket={"sim": 2}, max_clients=3
    )
    for i in range(50):
        limiter.allow("sim", f"198.51.100.{i}")
    assert len(limiter._buckets) == 3

    # 2. HTTP-verify 429 + Retry-After + immunity to leftmost X-Forwarded-For spoofing
    cfg = Settings(
        app_secret_key=SecretStr("sec-test-key"),
        captcha_enabled=False,
        rate_limit_sim_rpm=10,
    )
    app = create_app(
        cfg,
        rate_limiter=PerIPRateLimiter(
            rpm_by_bucket={"sim": 10, "ops": 20, "eval": 60},
            burst_by_bucket={"sim": 2, "ops": 5, "eval": 15},
        ),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        r1 = await client.post(
            "/api/simulator/verify-captcha",
            json={"token": ""},
            headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.9"},
        )
        r2 = await client.post(
            "/api/simulator/verify-captcha",
            json={"token": ""},
            headers={"X-Forwarded-For": "2.2.2.2, 203.0.113.9"},
        )
        r3 = await client.post(
            "/api/simulator/verify-captcha",
            json={"token": ""},
            headers={"X-Forwarded-For": "3.3.3.3, 203.0.113.9"},
        )
        assert (r1.status_code, r2.status_code, r3.status_code) == (200, 200, 429)
        assert int(r3.headers["retry-after"]) >= 1


@pytest.mark.asyncio
async def test_is_eval_read_only_403_wall_and_zero_secret_leak_in_read_apis() -> None:
    engine = build_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    cfg = Settings(
        app_secret_key=SecretStr("sec-test-key"),
        tms_api_key=SecretStr("tms_default_1"),
        captcha_enabled=False,
    )
    eval_secret = "tms_eval_top_secret_xyz"
    async with factory() as s:
        conv = Conversation(
            tenant_hash=tenant_hash_for_key(eval_secret),
            awb="DLVEVALWALL1",
            ndr_id="NDREVALWALL1",
            brand="default",
            reason_code="CUSTOMER_NOT_REACHABLE",
            payment_mode="COD",
            customer_first_name="Meera",
            phone_hash="secret_phone_hash_123",
            phone_masked="9811****99",
            active_language="en",
            fsm_state="OPEN_NDR",
            owner="bot",
            status="open",
            is_eval=True,
            encrypted_eval_key=encrypt_eval_key(eval_secret, cfg),
        )
        s.add(conv)
        await s.commit()
        eval_id = str(conv.id)

    app = create_app(
        cfg,
        session_factory=factory,
        rate_limiter=PerIPRateLimiter(
            rpm_by_bucket={"sim": 600, "ops": 600, "eval": 600},
            burst_by_bucket={"sim": 100, "ops": 100, "eval": 100},
        ),
    )

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # All 6 mutation routes MUST return 403 Forbidden on is_eval=True
            blocked_calls = [
                ("POST", f"/api/conversations/{eval_id}/takeover", None),
                ("POST", f"/api/conversations/{eval_id}/handback", None),
                ("POST", f"/api/conversations/{eval_id}/agent-message", {"text": "hi"}),
                (
                    "POST",
                    f"/api/conversations/{eval_id}/override",
                    {"action": "rto", "payload": {"reason": "test"}},
                ),
                ("POST", f"/api/conversations/{eval_id}/simulate-customer", {"text": "hi"}),
                ("POST", f"/api/conversations/{eval_id}/simulate-timeout", None),
            ]
            for method, path, body in blocked_calls:
                resp = await client.request(method, path, json=body)
                assert resp.status_code == 403, f"Expected 403 on {path}, got {resp.status_code}"

            # Read endpoints work for auditing, and NEVER leak encrypted_eval_key or phone_hash
            r_list = await client.get("/api/conversations?include_eval=true")
            r_det = await client.get(f"/api/conversations/{eval_id}")
            assert r_list.status_code == 200 and r_det.status_code == 200
            for raw_body in (r_list.text, r_det.text):
                assert "encrypted_eval_key" not in raw_body
                assert "eval_key_expires_at" not in raw_body
                assert "phone_hash" not in raw_body
                assert "secret_phone_hash_123" not in raw_body
                assert eval_secret not in raw_body
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_internal_tick_auth_401_and_prod_503_fail_closed() -> None:
    cfg_dev = Settings(
        app_secret_key=SecretStr("sec-test-key"),
        internal_tick_secret=SecretStr("correct-secret"),
        environment="development",
    )
    app_dev = create_app(cfg_dev)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_dev), base_url="http://test"
    ) as client:
        assert (await client.post("/internal/tick")).status_code == 401
        assert (
            await client.post("/internal/tick", headers={"Authorization": "Bearer wrong"})
        ).status_code == 401
        assert (
            await client.post("/internal/tick", headers={"Authorization": "Basic abc"})
        ).status_code == 401

    cfg_prod = Settings(
        app_secret_key=SecretStr("prod-secret-key"),
        internal_tick_secret=SecretStr(""),
        environment="production",
    )
    app_prod = create_app(cfg_prod)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_prod), base_url="http://test"
    ) as client:
        assert (await client.post("/internal/tick")).status_code == 503


@pytest.mark.asyncio
async def test_turnstile_captcha_gates_simulator_but_never_eval() -> None:
    engine = build_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        s.add(BrandConfig(brand_name="default"))
        await s.commit()

    proxy = ChaosTMSProxy()
    ndr = _make_ndr(awb="DLVCAP1", ndr_id="NDRCAP1", phone="9877112233")
    proxy.ndrs = [ndr]
    proxy.seed_shipment("DLVCAP1", address=ndr["address"])

    async def _no_sleep(_sec: float) -> None:
        return None

    def _tms_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/v1/ndr":
            return httpx.Response(
                200, json={"data": [ndr], "page": 1, "per_page": 50, "next_page": None}
            )
        return proxy.handle(request)

    def _turnstile_handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        ok = "response=good-cf-token" in body
        return httpx.Response(200, json={"success": ok})

    tms_client = TMSClient(
        base_url="https://tms.mock",
        transport=httpx.MockTransport(_tms_handler),
        rate_limiter=PerKeyRateLimiter(
            interactive_rpm=600.0,
            interactive_burst=100.0,
            background_rpm=600.0,
            background_burst=100.0,
            sleep=_no_sleep,
        ),
        sleep=_no_sleep,
    )
    turnstile_client = httpx.AsyncClient(transport=httpx.MockTransport(_turnstile_handler))
    llm_router = LLMRouter(primary=ParityStubLLM())
    orch = Orchestrator(tms_client=tms_client, llm_router=llm_router)

    cfg = Settings(
        app_secret_key=SecretStr("sec-test-key"),
        tms_api_key=SecretStr("tms_default_cap"),
        captcha_enabled=True,
        turnstile_secret_key=SecretStr("cf_secret_123"),
        enable_eval_endpoints=True,
        enable_simulator=True,
    )
    app = create_app(
        cfg,
        tms_client=tms_client,
        llm_router=llm_router,
        orchestrator=orch,
        session_factory=factory,
        sim_sessions=SimSessionManager(max_turns=2),
        turnstile_http_client=turnstile_client,
        rate_limiter=PerIPRateLimiter(
            rpm_by_bucket={"sim": 600, "ops": 600, "eval": 600},
            burst_by_bucket={"sim": 100, "ops": 100, "eval": 100},
        ),
    )

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Unsigned simulator calls blocked with 401
            assert (await client.post("/api/sandbox/create-ndr", json={})).status_code == 401

            # 2. Failed Turnstile returns 403
            r_bad_cf = await client.post(
                "/api/simulator/verify-captcha", json={"token": "bad-token"}
            )
            assert r_bad_cf.status_code == 403

            # 3. Valid Turnstile mints X-Sim-Session -> works up to max_turns=2 -> 3rd returns 429
            r_ok_cf = await client.post(
                "/api/simulator/verify-captcha", json={"token": "good-cf-token"}
            )
            assert r_ok_cf.status_code == 200
            sim_token = r_ok_cf.json()["session_token"]

            # Tampered token rejected
            assert (
                await client.post(
                    "/api/sandbox/create-ndr",
                    json={},
                    headers={"X-Sim-Session": sim_token[:-4] + "0000"},
                )
            ).status_code == 401

            # Seed one live conversation so simulate-customer runs cleanly
            async with factory() as s:
                res = await orch.start_conversation(
                    s, api_key="tms_default_cap", ndr_event=ndr, is_eval=False
                )
                live_id = str(res.conversation_id)

            hdrs = {"X-Sim-Session": sim_token}
            assert (
                await client.post(
                    f"/api/conversations/{live_id}/simulate-customer",
                    json={"text": "hello"},
                    headers=hdrs,
                )
            ).status_code == 200
            assert (
                await client.post(
                    f"/api/conversations/{live_id}/simulate-customer",
                    json={"text": "hello again"},
                    headers=hdrs,
                )
            ).status_code == 200
            assert (
                await client.post(
                    f"/api/conversations/{live_id}/simulate-customer",
                    json={"text": "third turn"},
                    headers=hdrs,
                )
            ).status_code == 429

            # 4. /api/eval/* NEVER requires X-Sim-Session even when CAPTCHA_ENABLED=true!
            r_eval = await client.post(
                "/api/eval/conversations", json={"awb": "DLVCAP1", "tms_api_key": "tms_eval_cap"}
            )
            assert r_eval.status_code == 200
    finally:
        await turnstile_client.aclose()
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_scrubbed_500_handler_and_fernet_prod_startup_guard() -> None:
    cfg = Settings(app_secret_key=SecretStr("sec-test-key"), environment="development")
    ct = encrypt_eval_key("tms_secret_abc", cfg)
    assert "tms_secret_abc" not in ct
    assert decrypt_eval_key(ct, cfg) == "tms_secret_abc"
    with pytest.raises(ValueError):
        decrypt_eval_key(ct[:-4] + "XXXX", cfg)

    with pytest.raises(RuntimeError):
        validate_security_startup(
            Settings(app_secret_key=SecretStr(""), environment="production")
        )

    app = create_app(cfg)

    @app.get("/api/_test/unhandled-500")
    async def _boom() -> dict[str, str]:
        raise RuntimeError(
            "DB failed postgresql+asyncpg://u:supersecret@neon.tech/db "
            "Bearer tms_live_secret999 phone 9876543210"
        )

    captured: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(self.format(record))

    handler = _Capture()
    sec_logger = logging.getLogger("app.api.security")
    sec_logger.addHandler(handler)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            resp = await client.get("/api/_test/unhandled-500")
    finally:
        sec_logger.removeHandler(handler)

    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"] == "no-store"
    for secret in ("supersecret", "neon.tech", "tms_live_secret999", "9876543210", "Traceback"):
        assert secret not in resp.text
        assert all(secret not in line for line in captured)


def test_red_first_neon_url_auto_enables_ssl_unless_disabled() -> None:
    # 1. Neon URL missing ?sslmode=require MUST auto-default ssl="require" for asyncpg
    norm, cargs = normalize_database_url(
        "postgresql+asyncpg://user:pass@ep-demo-pooler.ap-southeast-1.aws.neon.tech/neondb"
    )
    assert norm.startswith("postgresql+asyncpg://")
    assert cargs.get("ssl") == "require"

    # 2. Explicit sslmode=disable MUST still be honored
    _, cargs_disabled = normalize_database_url(
        "postgresql://user:pass@ep-demo.aws.neon.tech/neondb?sslmode=disable"
    )
    assert cargs_disabled.get("ssl") is False

    # 3. Localhost Postgres without sslmode stays unaffected
    _, cargs_local = normalize_database_url("postgresql://user:pass@localhost:5432/devdb")
    assert "ssl" not in cargs_local
