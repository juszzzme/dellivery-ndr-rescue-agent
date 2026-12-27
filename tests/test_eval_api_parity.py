"""FastAPI ASGITransport parity tests for /api/eval/*, Ops Console, Brands & /internal/tick."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from chaos_tms_proxy import ChaosTMSProxy, FaultMode
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.dates import today_ist, valid_reattempt_dates
from app.agent.orchestrator import Orchestrator
from app.api.security import PerIPRateLimiter, encrypt_eval_key
from app.config import Settings
from app.db import (
    Base,
    BrandConfig,
    Conversation,
    LLMUsageLog,
    Message,
    OptOut,
    TMSWriteIntent,
    build_async_engine,
)
from app.llm.base import ExtractionResult, LLMProvider, UsageStats
from app.llm.router import LLMRouter
from app.main import create_app
from app.tms.client import TMSClient
from app.tms.rate_limiter import PerKeyRateLimiter, tenant_hash_for_key


def _stub_usage(cost_inr: str = "0.020000") -> UsageStats:
    return UsageStats(
        provider="stub",
        model="stub-v1",
        prompt_tokens=60,
        cached_tokens=0,
        completion_tokens=20,
        cost_inr=Decimal(cost_inr),
        latency_ms=12,
    )


class ParityStubLLM(LLMProvider):
    """Deterministic zero-network LLM stub tracking invocation count."""

    provider_name = "stub"
    model_name = "stub-v1"

    def __init__(self) -> None:
        self.extract_calls = 0

    def is_configured(self) -> bool:
        return True

    async def extract(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[ExtractionResult, UsageStats]:
        del system_prompt
        self.extract_calls += 1
        lower = user_prompt.lower()
        if "kal shaam" in lower or "tomorrow evening" in lower:
            next_date = valid_reattempt_dates(today_ist())[0].isoformat()
            return (
                ExtractionResult(
                    intent="provide_slot",
                    detected_language="hinglish" if "kal" in lower else "en",
                    requested_date_iso=next_date,
                    slot="evening",
                    confidence=0.96,
                ),
                _stub_usage(),
            )
        if "prepaid" in lower or "online pay" in lower:
            return (
                ExtractionResult(
                    intent="switch_prepaid",
                    detected_language="en" if "online" in lower else "hinglish",
                    confidence=0.96,
                ),
                _stub_usage(),
            )
        return (
            ExtractionResult(intent="unclear", detected_language="en", confidence=0.4),
            _stub_usage(),
        )

    async def draft_reply(self, system_prompt: str, user_prompt: str) -> tuple[str, UsageStats]:
        del system_prompt, user_prompt
        return "ok", _stub_usage("0.000000")


def _make_ndr(
    *,
    awb: str,
    ndr_id: str,
    phone: str = "9811111111",
    brand: str = "FabVibe",
    reason_code: str = "CUSTOMER_NOT_REACHABLE",
    lang: str = "hinglish",
) -> dict[str, Any]:
    return {
        "ndr_id": ndr_id,
        "awb": awb,
        "brand": brand,
        "reason_code": reason_code,
        "courier_remark": "Phone switched off",
        "attempt_no": 1,
        "attempted_at": "2026-12-26T04:00:00Z",
        "payment_mode": "COD",
        "cod_amount": 799,
        "customer": {"name": "Rohan Sharma", "phone": phone, "preferred_language": lang},
        "address": {"line1": "21 Park Street", "city": "Pune", "pincode": "411021"},
        "items": [{"sku": "FV-1", "name": "Kurta", "qty": 1}],
    }


async def _build_parity_harness(
    *,
    enable_eval: bool = True,
    enable_sim: bool = True,
    captcha_enabled: bool = False,
):
    engine = build_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with factory() as s:
        s.add(BrandConfig(brand_name="default"))
        await s.commit()

    proxy = ChaosTMSProxy()
    default_key = "tms_default_key_111"
    eval_key = "tms_eval_key_999"

    async def _no_sleep(_sec: float) -> None:
        return None

    orig_handle = proxy.handle

    def _transport_handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("Authorization") == "Bearer bad_key":
            return httpx.Response(
                401, json={"error": {"code": "UNAUTHORIZED", "message": "Invalid key"}}
            )
        if request.method == "GET" and request.url.path == "/v1/ndr":
            awb_q = request.url.params.get("awb")
            if awb_q:
                items = [x for x in proxy.ndrs if x["awb"] == awb_q]
                return httpx.Response(
                    200, json={"data": items, "page": 1, "per_page": 50, "next_page": None}
                )
            return orig_handle(request)
        if request.method == "POST" and request.url.path == "/v1/sandbox/ndr":
            body = request.read()
            import json

            parsed = json.loads(body.decode("utf-8")) if body else {}
            allowed_keys = {"reason_code", "language", "customer_name"}
            extra_keys = set(parsed.keys()) - allowed_keys
            if extra_keys:
                return httpx.Response(
                    422,
                    json={
                        "error": {
                            "code": "INVALID_FIELDS",
                            "message": f"Undocumented sandbox fields: {sorted(extra_keys)}",
                        }
                    },
                )
            seq = len(proxy.shipments) + 1
            awb = f"DLVSBX{seq}"
            ndr = _make_ndr(
                awb=awb,
                ndr_id=f"NDR-{awb}",
                phone=f"989900{seq:04d}",
                brand="Wakefit",
                reason_code=parsed.get("reason_code") or "CUSTOMER_NOT_REACHABLE",
                lang=parsed.get("language") or "hinglish",
            )
            proxy.seed_shipment(awb, address=ndr["address"])
            proxy.ndrs.append(ndr)
            return httpx.Response(201, json=ndr)
        return orig_handle(request)

    tms_client = TMSClient(
        base_url="https://tms.mock",
        transport=httpx.MockTransport(_transport_handler),
        rate_limiter=PerKeyRateLimiter(
            interactive_rpm=600.0,
            interactive_burst=100.0,
            background_rpm=600.0,
            background_burst=100.0,
            sleep=_no_sleep,
        ),
        sleep=_no_sleep,
        max_attempts=3,
    )
    stub_llm = ParityStubLLM()
    llm_router = LLMRouter(primary=stub_llm)
    orchestrator = Orchestrator(tms_client=tms_client, llm_router=llm_router)
    cfg = Settings(
        app_secret_key=SecretStr("phase3-parity-secret-key"),
        tms_api_key=SecretStr(default_key),
        internal_tick_secret=SecretStr("phase3-tick-secret"),
        enable_eval_endpoints=enable_eval,
        enable_simulator=enable_sim,
        captcha_enabled=captcha_enabled,
        environment="development",
    )
    app = create_app(
        cfg,
        tms_client=tms_client,
        llm_router=llm_router,
        orchestrator=orchestrator,
        session_factory=factory,
        rate_limiter=PerIPRateLimiter(
            rpm_by_bucket={"sim": 600, "ops": 600, "eval": 600},
            burst_by_bucket={"sim": 100, "ops": 100, "eval": 100},
        ),
    )
    return engine, factory, app, proxy, stub_llm, tms_client, cfg, default_key, eval_key


@pytest.mark.asyncio
async def test_eval_contract_parity_sync_writeback_drop_after_commit_and_key_purge() -> None:
    engine, factory, app, proxy, _, tms_client, _, _, eval_key = await _build_parity_harness()
    ndr = _make_ndr(awb="DLVEVAL101", ndr_id="NDREVAL101", phone="9811110001")
    proxy.ndrs = [ndr]
    proxy.seed_shipment("DLVEVAL101", address=ndr["address"])

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            r0 = await client.post(
                "/api/eval/conversations", json={"awb": "DLVEVAL101", "tms_api_key": eval_key}
            )
            assert r0.status_code == 200
            d0 = r0.json()
            assert set(d0.keys()) == {"conversation_id", "messages"}
            assert len(d0["messages"]) == 1 and set(d0["messages"][0].keys()) == {"text"}
            conv_id = d0["conversation_id"]

            # Fernet ciphertext stored (never plaintext) & double-start is idempotent
            async with factory() as s:
                conv = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(conv_id))
                    )
                ).scalar_one()
                assert conv.is_eval is True
                assert conv.encrypted_eval_key is not None
                assert eval_key not in conv.encrypted_eval_key
                assert conv.eval_key_expires_at is not None

            r0_dup = await client.post(
                "/api/eval/conversations", json={"awb": "DLVEVAL101", "tms_api_key": eval_key}
            )
            assert r0_dup.status_code == 200
            assert r0_dup.json()["conversation_id"] == conv_id
            assert r0_dup.json()["messages"] == d0["messages"]

            # Turn 1 -> AWAITING_CONFIRMATION
            r1 = await client.post(
                f"/api/eval/conversations/{conv_id}/messages", json={"text": "kal shaam bhej do"}
            )
            assert r1.status_code == 200
            assert set(r1.json().keys()) == {"messages"} and len(r1.json()["messages"]) == 1

            # Turn 2 under DROP_AFTER_COMMIT -> reconciles synchronously BEFORE HTTP 200
            proxy.faults_by_awb["DLVEVAL101"] = FaultMode.DROP_AFTER_COMMIT
            r2 = await client.post(
                f"/api/eval/conversations/{conv_id}/messages", json={"text": "haan confirm"}
            )
            assert r2.status_code == 200
            assert proxy.upstream_mutation_count["DLVEVAL101"] == 1
            assert proxy.get_shipment_count["DLVEVAL101"] >= 1

            # Key stays encrypted on `resolved` until 2h TTL so late STOP can still write TMS
            async with factory() as s:
                conv = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(conv_id))
                    )
                ).scalar_one()
                assert conv.status == "resolved"
                assert conv.encrypted_eval_key is not None

            # Late STOP after `resolved` MUST commit TMS /opt-out AND immediately purge key!
            r3 = await client.post(
                f"/api/eval/conversations/{conv_id}/messages", json={"text": "STOP"}
            )
            assert r3.status_code == 200 and len(r3.json()["messages"]) == 1
            assert proxy.upstream_mutation_count["DLVEVAL101"] == 2
            async with factory() as s:
                conv = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(conv_id))
                    )
                ).scalar_one()
                assert conv.status == "opted_out"
                assert conv.encrypted_eval_key is None
                assert conv.eval_key_expires_at is None
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_red_first_late_stop_after_escalated_and_expired_key_410_vs_non_stop_200() -> None:
    engine, factory, app, proxy, _, tms_client, _, _, eval_key = await _build_parity_harness()
    ndr_esc = _make_ndr(awb="DLVEVESC1", ndr_id="NDREVESC1", phone="9811990001")
    ndr_exp = _make_ndr(awb="DLVEVEXP2", ndr_id="NDREVEXP2", phone="9811990002")
    proxy.ndrs = [ndr_esc, ndr_exp]
    for item in proxy.ndrs:
        proxy.seed_shipment(item["awb"], address=item["address"])

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Abuse -> escalated (0 TMS writes, key kept), then STOP -> TMS /opt-out + key purged
            r0 = await client.post(
                "/api/eval/conversations", json={"awb": "DLVEVESC1", "tms_api_key": eval_key}
            )
            esc_id = r0.json()["conversation_id"]
            r_abuse = await client.post(
                f"/api/eval/conversations/{esc_id}/messages",
                json={"text": "you bloody idiots are completely useless"},
            )
            assert r_abuse.status_code == 200
            assert proxy.upstream_mutation_count["DLVEVESC1"] == 0

            r_stop = await client.post(
                f"/api/eval/conversations/{esc_id}/messages", json={"text": "STOP"}
            )
            assert r_stop.status_code == 200 and len(r_stop.json()["messages"]) == 1
            assert proxy.upstream_mutation_count["DLVEVESC1"] == 1
            async with factory() as s:
                conv = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(esc_id))
                    )
                ).scalar_one()
                assert conv.status == "opted_out"
                assert conv.encrypted_eval_key is None
                assert conv.eval_key_expires_at is None

            # 2. Resolved + expired key: non-STOP returns 200 ack, STOP returns 410 Gone
            re0 = await client.post(
                "/api/eval/conversations", json={"awb": "DLVEVEXP2", "tms_api_key": eval_key}
            )
            res_id = re0.json()["conversation_id"]
            await client.post(
                f"/api/eval/conversations/{res_id}/messages", json={"text": "kal shaam bhej do"}
            )
            await client.post(
                f"/api/eval/conversations/{res_id}/messages", json={"text": "haan confirm"}
            )
            async with factory() as s:
                conv = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(res_id))
                    )
                ).scalar_one()
                conv.eval_key_expires_at = datetime.now(UTC) - timedelta(minutes=5)
                await s.commit()

            r_non_stop = await client.post(
                f"/api/eval/conversations/{res_id}/messages", json={"text": "thank you"}
            )
            assert r_non_stop.status_code == 200 and len(r_non_stop.json()["messages"]) == 1

            r_late_stop = await client.post(
                f"/api/eval/conversations/{res_id}/messages", json={"text": "STOP"}
            )
            assert r_late_stop.status_code == 410
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_eval_opt_out_permanent_silence_expired_410_and_error_mapping() -> None:
    engine, factory, app, proxy, _, tms_client, _, default_key, eval_key = (
        await _build_parity_harness()
    )
    ndr_stop = _make_ndr(awb="DLVSTOP1", ndr_id="NDRSTOP1", phone="9822220001")
    ndr_stop2 = _make_ndr(awb="DLVSTOP2", ndr_id="NDRSTOP2", phone="9822220001")
    ndr_exp = _make_ndr(awb="DLVEXP1", ndr_id="NDREXP1", phone="9833330001")
    ndr_live = _make_ndr(awb="DLVLIVE1", ndr_id="NDRLIVE1", phone="9844440001")
    proxy.ndrs = [ndr_stop, ndr_stop2, ndr_exp, ndr_live]
    for item in proxy.ndrs:
        proxy.seed_shipment(item["awb"], address=item["address"])

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # STOP commits opt-out, purges key, and subsequent turns return {"messages": []}
            rs0 = await client.post(
                "/api/eval/conversations", json={"awb": "DLVSTOP1", "tms_api_key": eval_key}
            )
            stop_id = rs0.json()["conversation_id"]
            rs1 = await client.post(
                f"/api/eval/conversations/{stop_id}/messages", json={"text": "STOP"}
            )
            assert rs1.status_code == 200 and len(rs1.json()["messages"]) == 1
            assert proxy.upstream_mutation_count["DLVSTOP1"] == 1

            rs2 = await client.post(
                f"/api/eval/conversations/{stop_id}/messages", json={"text": "hello?"}
            )
            assert rs2.status_code == 200 and rs2.json() == {"messages": []}

            # Starting a new AWB for the same opted-out phone yields messages=[] & no stored key
            rs_again = await client.post(
                "/api/eval/conversations", json={"awb": "DLVSTOP2", "tms_api_key": eval_key}
            )
            assert rs_again.status_code == 200 and rs_again.json()["messages"] == []

            # Expired open eval key -> 410 Gone
            re0 = await client.post(
                "/api/eval/conversations", json={"awb": "DLVEXP1", "tms_api_key": eval_key}
            )
            exp_id = re0.json()["conversation_id"]
            async with factory() as s:
                conv = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(exp_id))
                    )
                ).scalar_one()
                conv.eval_key_expires_at = datetime.now(UTC) - timedelta(minutes=2)
                await s.commit()
            re1 = await client.post(
                f"/api/eval/conversations/{exp_id}/messages", json={"text": "hello"}
            )
            assert re1.status_code == 410

            # Upstream error mapping + non-eval conversation rejected with 404
            assert (
                await client.post(
                    "/api/eval/conversations", json={"awb": "DLVSTOP1", "tms_api_key": "bad_key"}
                )
            ).status_code == 401
            assert (
                await client.post(
                    "/api/eval/conversations", json={"awb": "DLV_MISSING", "tms_api_key": eval_key}
                )
            ).status_code == 404

            sbx = await client.post("/api/sandbox/create-ndr", json={"awb": "DLVNONEVAL"})
            live_id = sbx.json()["conversation_id"]
            assert (
                await client.post(
                    f"/api/eval/conversations/{live_id}/messages", json={"text": "hi"}
                )
            ).status_code == 404
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_eval_disabled_returns_404() -> None:
    engine, _, app, _, _, tms_client, _, _, _ = await _build_parity_harness(enable_eval=False)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            r = await client.post(
                "/api/eval/conversations", json={"awb": "DLV1", "tms_api_key": "k"}
            )
            assert r.status_code == 404
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_ops_takeover_pre_takeover_stop_handback_reset_and_opted_out_override() -> None:
    engine, factory, app, proxy, stub_llm, tms_client, _, _, _ = await _build_parity_harness()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # Create live NDR via sandbox endpoint (strictly 3 documented keys sent to TMS)
            created = await client.post(
                "/api/sandbox/create-ndr",
                json={"brand": "FabVibe", "customer_name": "Ops User"},
            )
            assert created.status_code == 200
            conv_id = created.json()["conversation_id"]
            ops_awb = created.json()["awb"]

            # Agent message blocked until human takes over (409)
            r_pre_agent = await client.post(
                f"/api/conversations/{conv_id}/agent-message", json={"text": "Hi from Ops"}
            )
            assert r_pre_agent.status_code == 409

            # Takeover -> normal customer message stays silent (0 LLM calls!)
            r_take = await client.post(f"/api/conversations/{conv_id}/takeover")
            assert r_take.status_code == 200 and r_take.json()["owner"] == "human"

            calls_before = stub_llm.extract_calls
            r_silent = await client.post(
                f"/api/conversations/{conv_id}/simulate-customer",
                json={"text": "kal shaam bhej do"},
            )
            assert r_silent.status_code == 200 and r_silent.json()["messages"] == []
            assert stub_llm.extract_calls == calls_before

            # Human agent message succeeds and scrubs raw 10-digit phone
            r_agent = await client.post(
                f"/api/conversations/{conv_id}/agent-message",
                json={"text": "Call us at 9876543210 anytime"},
            )
            assert r_agent.status_code == 200
            assert "9876543210" not in r_agent.json()["text"]
            assert "[PHONE_REDACTED]" in r_agent.json()["text"]

            # Pre-takeover STOP invariant: STILL opts out while owner == 'human'!
            r_stop = await client.post(
                f"/api/conversations/{conv_id}/simulate-customer", json={"text": "STOP"}
            )
            assert r_stop.status_code == 200
            assert r_stop.json()["status"] == "opted_out"
            assert len(r_stop.json()["messages"]) == 1
            assert proxy.upstream_mutation_count[ops_awb] == 1

            # Handback on terminal opted_out MUST NOT reopen conversation
            r_hb_term = await client.post(f"/api/conversations/{conv_id}/handback")
            assert r_hb_term.status_code == 200
            assert r_hb_term.json()["owner"] == "bot"
            assert r_hb_term.json()["status"] == "opted_out"

            # Manual override on opted_out commits TMS RTO with strictly 0 new messages
            async with factory() as s:
                msg_count_before = int(
                    (
                        await s.execute(
                            select(func.count(Message.id)).where(
                                Message.conversation_id == uuid.UUID(conv_id)
                            )
                        )
                    ).scalar_one()
                )
            r_ov = await client.post(
                f"/api/conversations/{conv_id}/override",
                json={"action": "rto", "payload": {"reason": "ops_manual_rto"}},
            )
            assert r_ov.status_code == 200
            assert r_ov.json()["status"] == "COMMITTED"
            assert r_ov.json()["conversation"]["status"] == "opted_out"
            assert r_ov.json()["conversation"]["outcome_action"] == "rto"
            assert proxy.upstream_mutation_count[ops_awb] == 2
            async with factory() as s:
                msg_count_after = int(
                    (
                        await s.execute(
                            select(func.count(Message.id)).where(
                                Message.conversation_id == uuid.UUID(conv_id)
                            )
                        )
                    ).scalar_one()
                )
            assert msg_count_after == msg_count_before

            # Escalated handback reset: ESCALATED_HUMAN -> open / OPEN_NDR -> bot resumes!
            c2 = await client.post(
                "/api/sandbox/create-ndr",
                json={"awb": "DLVESC1", "phone": "9855000002"},
            )
            esc_id = c2.json()["conversation_id"]
            async with factory() as s:
                row = (
                    await s.execute(
                        select(Conversation).where(Conversation.id == uuid.UUID(esc_id))
                    )
                ).scalar_one()
                row.status = "escalated"
                row.fsm_state = "ESCALATED_HUMAN"
                row.owner = "human"
                await s.commit()

            r_hb = await client.post(f"/api/conversations/{esc_id}/handback")
            assert r_hb.status_code == 200
            assert r_hb.json()["owner"] == "bot"
            assert r_hb.json()["status"] == "open"
            assert r_hb.json()["fsm_state"] == "OPEN_NDR"

            r_resume = await client.post(
                f"/api/conversations/{esc_id}/simulate-customer",
                json={"text": "kal shaam bhej do"},
            )
            assert r_resume.status_code == 200
            assert r_resume.json()["fsm_state"] == "AWAITING_CONFIRMATION"
            assert len(r_resume.json()["messages"]) == 1
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_brands_metrics_isolation_incremental_since_id_and_internal_tick() -> None:
    engine, factory, app, proxy, _, tms_client, cfg, default_key, eval_key = (
        await _build_parity_harness()
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Empty DB metrics: div-by-zero safe
            m_empty = await client.get("/api/metrics")
            assert m_empty.status_code == 200
            me = m_empty.json()
            assert me["total_ndrs"] == 0
            assert me["rescued_pct"] == 0.0
            assert me["median_ttr_seconds"] is None
            assert me["est_blended_cost_per_rescued_inr"] == 0.0
            assert me["llm_credit_status"]["primary_provider"] == "stub"

            # 2. Brand Config G2 CRUD + immediate effect on simulate-timeout
            assert (
                await client.put(
                    "/api/brands/QuickKart",
                    json={
                        "tone": "crisp",
                        "allowed_actions": ["invalid_action"],
                        "supported_languages": ["en"],
                        "max_reminders": 1,
                        "escalation_phone": "+91-1800-111-2222",
                    },
                )
            ).status_code == 422

            r_brand = await client.put(
                "/api/brands/QuickKart",
                json={
                    "tone": "crisp",
                    "allowed_actions": ["reattempt", "address", "rto"],
                    "supported_languages": ["en", "hinglish"],
                    "max_reminders": 0,
                    "escalation_phone": "+91-1800-111-2222",
                },
            )
            assert r_brand.status_code == 200
            brands = (await client.get("/api/brands")).json()
            assert [b["brand_name"] for b in brands] == ["default", "QuickKart"]

            # Immediate effect: QuickKart max_reminders=0 escalates on first timeout!
            qk = await client.post(
                "/api/sandbox/create-ndr",
                json={"awb": "DLVQK1", "brand": "QuickKart", "phone": "9866000001"},
            )
            qk_id = qk.json()["conversation_id"]
            r_to = await client.post(f"/api/conversations/{qk_id}/simulate-timeout")
            assert r_to.status_code == 200 and r_to.json()["action"] == "escalated"

            # 3. Seed 1 live rescued conv + 1 eval rescued conv to test KPI isolation & filters
            now = datetime.now(UTC)
            async with factory() as s:
                c_live = Conversation(
                    tenant_hash=tenant_hash_for_key(default_key),
                    awb="DLVMET1",
                    ndr_id="NDRMET1",
                    brand="FabVibe",
                    reason_code="ADDRESS_ISSUE",
                    payment_mode="COD",
                    customer_first_name="Asha",
                    phone_hash="h_asha",
                    phone_masked="9877****01",
                    active_language="hi",
                    fsm_state="RESOLVED",
                    owner="bot",
                    status="resolved",
                    outcome_action="reattempt",
                    address_meta={"city": "Pune", "tokens": {"[UNIT_1]": "Flat 402"}},
                    is_eval=False,
                    ndr_attempted_at=now - timedelta(seconds=600),
                    last_bot_at=now - timedelta(seconds=300),
                    resolved_at=now,
                )
                c_eval = Conversation(
                    tenant_hash=tenant_hash_for_key(eval_key),
                    awb="DLVMET_EVAL",
                    ndr_id="NDRMET_EVAL",
                    brand="FabVibe",
                    reason_code="ADDRESS_ISSUE",
                    payment_mode="COD",
                    customer_first_name="Eval",
                    phone_hash="h_eval",
                    phone_masked="9877****02",
                    active_language="en",
                    fsm_state="OPEN_NDR",
                    owner="bot",
                    status="open",
                    is_eval=True,
                    encrypted_eval_key=encrypt_eval_key(eval_key, cfg),
                    eval_key_expires_at=now - timedelta(minutes=10),
                    last_bot_at=now - timedelta(hours=4),
                )
                c_stale_live = Conversation(
                    tenant_hash=tenant_hash_for_key(default_key),
                    awb="DLVREM_TICK",
                    ndr_id="NDRREM_TICK",
                    brand="default",
                    reason_code="CUSTOMER_NOT_REACHABLE",
                    payment_mode="COD",
                    customer_first_name="Vikram",
                    phone_hash="h_vik",
                    phone_masked="9877****03",
                    active_language="en",
                    fsm_state="OPEN_NDR",
                    owner="bot",
                    status="open",
                    is_eval=False,
                    last_bot_at=now - timedelta(hours=3),
                    last_customer_at=None,
                )
                c_opted = Conversation(
                    tenant_hash=tenant_hash_for_key(default_key),
                    awb="DLVOPT_SKIP",
                    ndr_id="NDROPT_SKIP",
                    brand="default",
                    reason_code="CUSTOMER_NOT_REACHABLE",
                    payment_mode="COD",
                    customer_first_name="Opt",
                    phone_hash="h_opt_skip",
                    phone_masked="9877****04",
                    active_language="en",
                    fsm_state="OPEN_NDR",
                    owner="bot",
                    status="open",
                    is_eval=False,
                    last_bot_at=now - timedelta(hours=3),
                    last_customer_at=None,
                )
                s.add_all([c_live, c_eval, c_stale_live, c_opted])
                await s.flush()
                s.add(
                    OptOut(
                        tenant_hash=tenant_hash_for_key(default_key),
                        awb="DLVOPT_SKIP",
                        phone_hash="h_opt_skip",
                    )
                )
                s.add_all(
                    [
                        LLMUsageLog(
                            conversation_id=c_live.id,
                            provider="sarvam",
                            model="sarvam-105b-conversations",
                            cost_inr=Decimal("0.120000"),
                            is_eval=False,
                        ),
                        LLMUsageLog(
                            conversation_id=c_eval.id,
                            provider="sarvam",
                            model="sarvam-105b-conversations",
                            cost_inr=Decimal("5.000000"),
                            is_eval=True,
                        ),
                    ]
                )
                proxy.seed_shipment("DLVOUT_TICK")
                s.add(
                    TMSWriteIntent(
                        id=uuid.uuid4(),
                        idempotency_key="tick-outbox-retry-99",
                        tenant_hash=tenant_hash_for_key(default_key),
                        awb="DLVOUT_TICK",
                        conversation_id=c_stale_live.id,
                        action="rto",
                        payload={"reason": "customer_refused"},
                        status="UNKNOWN_OUTCOME",
                        attempts=1,
                        updated_at=now - timedelta(hours=1),
                    )
                )
                await s.commit()
                live_id = c_live.id

            # Queue filters + eval isolation + incremental ?since_id + tokens stripped
            q_live = (await client.get("/api/conversations?brand=FabVibe&language=hi")).json()
            assert q_live["total"] == 1 and q_live["items"][0]["awb"] == "DLVMET1"
            q_all = (await client.get("/api/conversations?include_eval=true&awb=DLVMET")).json()
            assert q_all["total"] == 2

            det = (await client.get(f"/api/conversations/{qk_id}?since_id=0")).json()
            assert len(det["messages"]) >= 2
            last_id = det["messages"][-1]["id"]
            det_inc = (await client.get(f"/api/conversations/{qk_id}?since_id={last_id}")).json()
            assert det_inc["messages"] == []

            det_live = (await client.get(f"/api/conversations/{live_id}")).json()
            assert "tokens" not in det_live["address_meta"]
            assert "Flat 402" not in str(det_live)

            # Metrics exclude eval cost & eval rows by default
            m_live = (await client.get("/api/metrics")).json()
            m_inc = (await client.get("/api/metrics?include_eval=true")).json()
            assert m_live["est_llm_cost_inr"] == pytest.approx(0.12, abs=1e-4)
            assert m_inc["est_llm_cost_inr"] == pytest.approx(5.12, abs=1e-4)
            assert m_live["rescued_count"] == 1
            assert m_live["median_ttr_seconds"] == pytest.approx(600.0, abs=2.0)
            assert m_live["est_blended_cost_per_rescued_inr"] > 0.88

            # 4. /internal/tick runs all 4 jobs (skips eval & opted-out reminders, purges eval key)
            proxy.ndrs = [_make_ndr(awb="DLVTICKNEW", ndr_id="NDRTICKNEW", phone="9888000001")]
            proxy.seed_shipment("DLVTICKNEW")
            rt = await client.post(
                "/internal/tick", headers={"Authorization": "Bearer phase3-tick-secret"}
            )
            assert rt.status_code == 200
            tick_body = rt.json()
            assert tick_body["polled_ndrs"] == 1
            assert tick_body["ingested"] == 1
            assert tick_body["reminders_processed"] == 1
            assert tick_body["outbox_retried"] == 1
            assert tick_body["eval_keys_purged"] == 1
            assert tick_body["timed_out"] is False
            assert tick_body["elapsed_ms"] >= 0
            assert set(tick_body["job_timings_ms"].keys()) == {
                "purge_eval_keys",
                "reminders",
                "outbox_retry",
                "poll_ndrs",
            }

            # 5. /api/sync-now is idempotent on already-ingested NDR
            rs = await client.post("/api/sync-now")
            assert rs.status_code == 200
            assert rs.json() == {"polled": 1, "started": 0, "skipped": 1}
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_red_first_prepaid_payment_link_surfaced_and_never_fabricated() -> None:
    engine, _, app, proxy, _, tms_client, _, _, eval_key = await _build_parity_harness()
    ndr_with_link = _make_ndr(
        awb="DLVPRE1",
        ndr_id="NDRPRE1",
        phone="9877110001",
        reason_code="COD_NOT_READY",
        lang="en",
    )
    ndr_no_link = _make_ndr(
        awb="DLVPRE2",
        ndr_id="NDRPRE2",
        phone="9877110002",
        reason_code="COD_NOT_READY",
        lang="en",
    )
    ndr_bad_link = _make_ndr(
        awb="DLVPRE3",
        ndr_id="NDRPRE3",
        phone="9877110003",
        reason_code="COD_NOT_READY",
        lang="hinglish",
    )
    proxy.ndrs = [ndr_with_link, ndr_no_link, ndr_bad_link]
    for item in proxy.ndrs:
        proxy.seed_shipment(item["awb"], address=item["address"])

    orig_apply = proxy._apply_mutation

    def _custom_apply(awb: str, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        res = orig_apply(awb, action, payload)
        if action == "payment-mode" and awb == "DLVPRE2":
            res.pop("payment_link", None)
        elif action == "payment-mode" and awb == "DLVPRE3":
            res["payment_link"] = "javascript:alert(1)"
        return res

    proxy._apply_mutation = _custom_apply  # type: ignore[method-assign]

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Verified https:// payment_link from TMS MUST be surfaced in confirmation reply
            r0 = await client.post(
                "/api/eval/conversations", json={"awb": "DLVPRE1", "tms_api_key": eval_key}
            )
            c1 = r0.json()["conversation_id"]
            await client.post(
                f"/api/eval/conversations/{c1}/messages", json={"text": "switch to online pay"}
            )
            r_conf1 = await client.post(
                f"/api/eval/conversations/{c1}/messages", json={"text": "yes confirm"}
            )
            assert r_conf1.status_code == 200
            reply1 = r_conf1.json()["messages"][0]["text"]
            assert "https://pay.dellivery.example/DLVPRE1" in reply1
            assert "shortly" not in reply1.lower()

            # 2. Missing payment_link MUST NOT fabricate any URL
            r0_b = await client.post(
                "/api/eval/conversations", json={"awb": "DLVPRE2", "tms_api_key": eval_key}
            )
            c2 = r0_b.json()["conversation_id"]
            await client.post(
                f"/api/eval/conversations/{c2}/messages", json={"text": "switch to online pay"}
            )
            r_conf2 = await client.post(
                f"/api/eval/conversations/{c2}/messages", json={"text": "yes confirm"}
            )
            reply2 = r_conf2.json()["messages"][0]["text"]
            assert "http://" not in reply2 and "https://" not in reply2 and "upi://" not in reply2

            # 3. Non-http/https payment_link (e.g. javascript:) MUST be rejected & never echoed
            r0_c = await client.post(
                "/api/eval/conversations", json={"awb": "DLVPRE3", "tms_api_key": eval_key}
            )
            c3 = r0_c.json()["conversation_id"]
            await client.post(
                f"/api/eval/conversations/{c3}/messages", json={"text": "prepaid kar do"}
            )
            r_conf3 = await client.post(
                f"/api/eval/conversations/{c3}/messages", json={"text": "haan confirm"}
            )
            reply3 = r_conf3.json()["messages"][0]["text"]
            assert "javascript:" not in reply3
            assert "http://" not in reply3 and "https://" not in reply3
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_red_first_internal_tick_caps_ndr_polling_to_max_pages_2() -> None:
    engine, _, app, proxy, _, tms_client, _, _, _ = await _build_parity_harness()
    # Seed 130 open NDRs (3 pages at per_page=50) -> /internal/tick MUST cap at 2 pages (100)
    proxy.ndrs = [
        _make_ndr(awb=f"DLVPAGE{i:03d}", ndr_id=f"NDRPAGE{i:03d}", phone=f"981200{i:04d}")
        for i in range(130)
    ]
    for item in proxy.ndrs:
        proxy.seed_shipment(item["awb"], address=item["address"])

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            rt = await client.post(
                "/internal/tick", headers={"Authorization": "Bearer phase3-tick-secret"}
            )
            assert rt.status_code == 200
            body = rt.json()
            assert body["polled_ndrs"] == 100
            assert body["ingested"] == 100
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_red_first_sandbox_create_ndr_honors_non_default_brand_locally() -> None:
    engine, factory, app, _, _, tms_client, _, _, _ = await _build_parity_harness()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            # Explicit non-default brand MUST override TMS's default "Wakefit" locally
            r_custom = await client.post(
                "/api/sandbox/create-ndr",
                json={
                    "reason_code": "COD_NOT_READY",
                    "preferred_language": "en",
                    "brand": "FabVibe",
                    "customer_name": "Priya",
                },
            )
            assert r_custom.status_code == 200
            c_custom_id = uuid.UUID(r_custom.json()["conversation_id"])

            # Default brand MUST preserve TMS's realistic brand ("Wakefit")
            r_default = await client.post(
                "/api/sandbox/create-ndr",
                json={
                    "reason_code": "COD_NOT_READY",
                    "preferred_language": "en",
                    "brand": "default",
                    "customer_name": "Riya",
                },
            )
            assert r_default.status_code == 200
            c_default_id = uuid.UUID(r_default.json()["conversation_id"])

            async with factory() as s:
                c_custom = (
                    await s.execute(select(Conversation).where(Conversation.id == c_custom_id))
                ).scalar_one()
                c_default = (
                    await s.execute(select(Conversation).where(Conversation.id == c_default_id))
                ).scalar_one()
                assert c_custom.brand == "FabVibe"
                assert c_default.brand == "Wakefit"
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_red_first_sandbox_create_ndr_randomizes_mock_kurta_item() -> None:
    """Sandbox NDR creation keeps upstream POST strictly 3 keys and replaces hardcoded Kurta."""
    engine, factory, app, _, _, tms_client, _, _, _ = await _build_parity_harness()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            turn0_texts: set[str] = set()
            for i in range(6):
                resp = await client.post(
                    "/api/sandbox/create-ndr",
                    json={
                        "reason_code": "COD_NOT_READY",
                        "preferred_language": "en",
                        "brand": "default",
                        "customer_name": f"Buyer{i}",
                    },
                )
                assert resp.status_code == 200
                msgs = resp.json()["messages"]
                assert len(msgs) == 1
                text = msgs[0]["text"]
                assert "Kurta" not in text
                turn0_texts.add(text)
            assert len(turn0_texts) >= 2
    finally:
        await tms_client.aclose()
        await engine.dispose()
