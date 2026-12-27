"""Red-First tests for POST /internal/tick wall-clock budget, job ordering & timing telemetry."""

from __future__ import annotations

from datetime import timedelta

import httpx
import pytest
from test_eval_api_parity import _build_parity_harness, _make_ndr

from app.agent.orchestrator_types import utc_now
from app.db.models import Conversation, TMSWriteIntent
from app.tms.rate_limiter import tenant_hash_for_key


@pytest.mark.asyncio
async def test_red_first_tick_returns_timing_and_runs_fast_jobs_first() -> None:
    """Tick must return elapsed_ms, timed_out, job_timings_ms and run DB jobs before NDR poll."""
    engine, factory, app, proxy, _, tms_client, _, _, _ = await _build_parity_harness()
    default_tenant = tenant_hash_for_key("phase3-default-key")
    now = utc_now()

    async with factory() as session:
        # 1. Expired eval key (Job 1: fast DB purge)
        session.add(
            Conversation(
                tenant_hash="eval_tenant_hash",
                awb="DLVPURGE1",
                ndr_id="NDRPURGE1",
                brand="default",
                reason_code="CUSTOMER_NOT_REACHABLE",
                phone_hash="hash_purge_1",
                phone_masked="XXXXXX0001",
                status="open",
                fsm_state="INITIAL_OUTREACH",
                owner="bot",
                is_eval=True,
                encrypted_eval_key="fernet-ciphertext",
                eval_key_expires_at=now - timedelta(hours=3),
            )
        )
        # 2. Due reminder (Job 2: fast DB reminder)
        session.add(
            Conversation(
                tenant_hash=default_tenant,
                awb="DLVREM1",
                ndr_id="NDRREM1",
                brand="default",
                reason_code="CUSTOMER_NOT_REACHABLE",
                phone_hash="hash_rem_1",
                phone_masked="XXXXXX0002",
                status="open",
                fsm_state="INITIAL_OUTREACH",
                owner="bot",
                is_eval=False,
                last_bot_at=now - timedelta(hours=3),
                last_customer_at=None,
            )
        )
        await session.commit()

    # Seed 5 open NDRs to poll (Job 4)
    proxy.ndrs = [
        _make_ndr(awb=f"DLVBUD{i}", ndr_id=f"NDRBUD{i}", phone=f"981100000{i}")
        for i in range(5)
    ]
    for item in proxy.ndrs:
        proxy.seed_shipment(item["awb"], address=item["address"])

    # Simulate a monotonic clock that stays fast during DB jobs + first 2 NDRs,
    # then crosses the 25s budget during NDR #2 so NDRs #3..#5 are skipped cleanly.
    current_time = [0.0]

    def fake_clock() -> float:
        return current_time[0]

    orig_start = app.state.orchestrator.start_conversation
    ingested_calls = [0]

    async def slow_start(*args, **kwargs):
        res = await orig_start(*args, **kwargs)
        ingested_calls[0] += 1
        current_time[0] += 13.0
        return res

    app.state.orchestrator.start_conversation = slow_start  # type: ignore[method-assign]
    app.state.tick_clock = fake_clock
    app.state.tick_budget_seconds = 25.0

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            rt = await client.post(
                "/internal/tick", headers={"Authorization": "Bearer phase3-tick-secret"}
            )
            assert rt.status_code == 200
            body = rt.json()

            # Fast DB jobs MUST have completed before budget ran out during NDR ingestion
            assert body["eval_keys_purged"] == 1
            assert body["reminders_processed"] == 1
            assert body["polled_ndrs"] == 5
            assert body["ingested"] < 5
            assert body["timed_out"] is True
            assert isinstance(body["elapsed_ms"], int)
            assert body["elapsed_ms"] >= 25000
            assert set(body["job_timings_ms"].keys()) == {
                "purge_eval_keys",
                "reminders",
                "outbox_retry",
                "poll_ndrs",
            }
    finally:
        await tms_client.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_red_first_tick_stops_outbox_retry_when_budget_exhausted() -> None:
    """When budget expires mid-outbox, tick must return HTTP 200 with timed_out=True."""
    engine, factory, app, proxy, _, tms_client, _, _, _ = await _build_parity_harness()
    default_tenant = tenant_hash_for_key("phase3-default-key")
    now = utc_now()

    async with factory() as session:
        for i in range(4):
            awb = f"DLVOUT{i}"
            proxy.seed_shipment(awb)
            conv = Conversation(
                tenant_hash=default_tenant,
                awb=awb,
                ndr_id=f"NDROUT{i}",
                brand="default",
                reason_code="CUSTOMER_REFUSED",
                phone_hash=f"hash_out_{i}",
                phone_masked=f"XXXXXX001{i}",
                status="open",
                fsm_state="AWAITING_CONFIRMATION",
                owner="bot",
                is_eval=False,
            )
            session.add(conv)
            await session.flush()
            session.add(
                TMSWriteIntent(
                    conversation_id=conv.id,
                    tenant_hash=default_tenant,
                    awb=awb,
                    action="rto",
                    idempotency_key=f"idem-out-{i}",
                    payload={"reason": "customer_refused"},
                    status="UNKNOWN_OUTCOME",
                    created_at=now - timedelta(minutes=10),
                    updated_at=now - timedelta(minutes=10),
                )
            )
        await session.commit()

    # Budget is already expired right after fast DB jobs (purge + reminders)
    call_count = 0

    def fake_clock() -> float:
        nonlocal call_count
        call_count += 1
        # First 5 calls are start + purge + reminders (<1s); after that jump past 25s
        return 0.05 * call_count if call_count <= 5 else 30.0

    app.state.tick_clock = fake_clock
    app.state.tick_budget_seconds = 25.0

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            rt = await client.post(
                "/internal/tick", headers={"Authorization": "Bearer phase3-tick-secret"}
            )
            assert rt.status_code == 200
            body = rt.json()
            assert body["timed_out"] is True
            assert body["outbox_retried"] < 4
            assert body["polled_ndrs"] == 0
    finally:
        await tms_client.aclose()
        await engine.dispose()
