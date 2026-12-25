"""Phase 1 Chaos & Contract Tests for PerKeyRateLimiter, TMSClient, Outbox, and DB Retry."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from chaos_tms_proxy import ChaosTMSProxy, FaultMode
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import BrandConfig, ShipmentEvent, TMSWriteIntent, with_db_retry
from app.tms import (
    PerKeyRateLimiter,
    TMSClient,
    TMSClientError,
    TMSWriteInFlightError,
    claim_retryable_intents,
    execute_tms_write,
    make_idempotency_key,
    retry_write_intent,
    shipment_matches_payload,
    tenant_hash_for_key,
)


async def _noop_sleep(_seconds: float) -> None:
    return None


@pytest.mark.asyncio
async def test_drop_after_commit_reconciles_with_zero_duplicate_posts(
    db_session: AsyncSession,
) -> None:
    """DROP_AFTER_COMMIT: TMS commits then drops socket -> reconciles via GET, strictly 1 POST."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_DROP_1")
    proxy.set_fault("DLV_DROP_1", FaultMode.DROP_AFTER_COMMIT)

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        result = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_DROP_1",
            ndr_id="NDR101",
            action="reattempt",
            payload={"date": "2026-12-26", "slot": "evening", "note": "Customer confirmed"},
        )

    assert result.status == "COMMITTED"
    assert result.reconciled is True
    assert result.deduplicated is False
    assert proxy.upstream_mutation_count["DLV_DROP_1"] == 1
    assert proxy.post_attempts["DLV_DROP_1"] == 1
    assert proxy.get_shipment_count["DLV_DROP_1"] == 1

    intent = (
        await db_session.execute(
            select(TMSWriteIntent).where(TMSWriteIntent.idempotency_key == result.idempotency_key)
        )
    ).scalar_one()
    assert intent.status == "COMMITTED"

    events = (
        (
            await db_session.execute(
                select(ShipmentEvent)
                .where(ShipmentEvent.awb == "DLV_DROP_1")
                .order_by(ShipmentEvent.id)
            )
        )
        .scalars()
        .all()
    )
    assert [e.event_type for e in events] == ["TMS_WRITE_PENDING", "TMS_RECONCILED"]


@pytest.mark.asyncio
async def test_drop_before_commit_retries_with_same_idempotency_key(
    db_session: AsyncSession,
) -> None:
    """DROP_BEFORE_COMMIT: GET sees no mutation -> retries POST with exact same Idempotency-Key."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_DROP_BEFORE")
    proxy.set_fault("DLV_DROP_BEFORE", FaultMode.DROP_BEFORE_COMMIT)

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        result = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_DROP_BEFORE",
            ndr_id="NDR102",
            action="reattempt",
            payload={"date": "2026-12-26", "slot": "morning", "note": ""},
        )

    assert result.status == "COMMITTED"
    assert result.reconciled is False
    assert proxy.post_attempts["DLV_DROP_BEFORE"] == 2
    assert proxy.upstream_mutation_count["DLV_DROP_BEFORE"] == 1
    keys = proxy.seen_idempotency_keys["DLV_DROP_BEFORE"]
    assert len(keys) == 2 and keys[0] == keys[1] == result.idempotency_key


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fault_mode",
    [FaultMode.RATE_LIMIT_BURST_SECONDS, FaultMode.RATE_LIMIT_BURST_HTTP_DATE],
)
async def test_rate_limit_429_retry_after_seconds_and_http_date(
    db_session: AsyncSession,
    fault_mode: FaultMode,
) -> None:
    """RATE_LIMIT_BURST: 429 with Retry-After (seconds or HTTP-date) backs off and succeeds."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_429")
    proxy.set_fault("DLV_429", fault_mode)
    sleeps: list[float] = []

    async def record_sleep(dt: float) -> None:
        sleeps.append(dt)

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=record_sleep,
        rng=lambda a, b: (a + b) / 2.0,
    ) as client:
        result = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_429",
            ndr_id="NDR103",
            action="reattempt",
            payload={"date": "2026-12-28", "slot": "afternoon", "note": ""},
        )

    assert result.status == "COMMITTED"
    assert proxy.upstream_mutation_count["DLV_429"] == 1
    assert len(sleeps) >= 1 and all(s > 0 for s in sleeps)


@pytest.mark.asyncio
async def test_random_500_recovers_with_jittered_backoff(db_session: AsyncSession) -> None:
    """RANDOM_500: two 500 responses followed by 200 succeed within retry budget."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_500")
    proxy.set_fault("DLV_500", FaultMode.RANDOM_500)

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        result = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_500",
            ndr_id="NDR104",
            action="payment-mode",
            payload={"mode": "prepaid"},
        )

    assert result.status == "COMMITTED"
    assert proxy.post_attempts["DLV_500"] == 3
    assert proxy.upstream_mutation_count["DLV_500"] == 1
    assert result.tms_response["payment_mode"] == "PREPAID_PENDING"


@pytest.mark.asyncio
async def test_concurrent_double_submit_produces_strictly_one_mutation(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """CONCURRENT_DOUBLE_SUBMIT: two simultaneous writes -> strictly 1 upstream mutation."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_CONC")
    payload = {"date": "2026-12-29", "slot": "evening", "note": ""}

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:

        async def _submit() -> object:
            async with db_session_factory() as sess:
                return await execute_tms_write(
                    sess,
                    client,
                    api_key="tms_key_live",
                    awb="DLV_CONC",
                    ndr_id="NDR105",
                    action="reattempt",
                    payload=payload,
                )

        res1, res2 = await asyncio.gather(_submit(), _submit())

    assert proxy.upstream_mutation_count["DLV_CONC"] == 1
    assert proxy.post_attempts["DLV_CONC"] == 1
    assert sorted([res1.deduplicated, res2.deduplicated]) == [False, True]
    assert res1.idempotency_key == res2.idempotency_key


@pytest.mark.asyncio
async def test_sunday_422_is_permanent_failure_with_zero_retries(
    db_session: AsyncSession,
) -> None:
    """422 SUNDAY must NEVER retry and must persist FAILED_PERMANENT."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_SUN")

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        with pytest.raises(TMSClientError) as exc_info:
            await execute_tms_write(
                db_session,
                client,
                api_key="tms_key_live",
                awb="DLV_SUN",
                ndr_id="NDR106",
                action="reattempt",
                payload={"date": "2026-12-27", "slot": "morning", "note": ""},
            )
        assert exc_info.value.status_code == 422
        assert exc_info.value.error_code == "SUNDAY"

        # Second identical call short-circuits from DB without hitting TMS again
        with pytest.raises(TMSClientError):
            await execute_tms_write(
                db_session,
                client,
                api_key="tms_key_live",
                awb="DLV_SUN",
                ndr_id="NDR106",
                action="reattempt",
                payload={"date": "2026-12-27", "slot": "morning", "note": ""},
            )

    assert proxy.post_attempts["DLV_SUN"] == 1
    assert proxy.upstream_mutation_count["DLV_SUN"] == 0


@pytest.mark.asyncio
async def test_stale_reattempt_does_not_falsely_reconcile_new_slot() -> None:
    """Exact reconciliation must check BOTH date AND slot (never fool on earlier reattempts)."""
    stale_shipment = {
        "status": "REATTEMPT_SCHEDULED",
        "next_attempt": {"date": "2026-12-28", "slot": "morning"},
        "timeline": [
            {"event": "REATTEMPT_SCHEDULED", "detail": "2026-12-29 evening"},
        ],
    }
    assert (
        shipment_matches_payload(
            stale_shipment, "reattempt", {"date": "2026-12-29", "slot": "evening"}
        )
        is False
    )
    assert (
        shipment_matches_payload(
            stale_shipment, "reattempt", {"date": "2026-12-28", "slot": "morning"}
        )
        is True
    )


@pytest.mark.asyncio
async def test_pincode_10_min_ttl_cache_and_pagination() -> None:
    """Pincode GETs are cached for 10 min; list_open_ndrs paginates until next_page is null."""
    proxy = ChaosTMSProxy()
    proxy.pincodes["411021"] = {"pincode": "411021", "valid": True, "serviceable": True}
    proxy.ndrs = [{"ndr_id": f"N{i}"} for i in range(5)]

    clk = [1000.0]
    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        clock=lambda: clk[0],
        sleep=_noop_sleep,
    ) as client:
        p1 = await client.check_pincode("tms_key_1", "411021")
        p1["mutated_by_caller"] = True
        p2 = await client.check_pincode("tms_key_1", "411021")
        assert "mutated_by_caller" not in p2
        assert proxy.pincode_get_count["411021"] == 1

        clk[0] += 601.0  # past 600s TTL
        await client.check_pincode("tms_key_1", "411021")
        assert proxy.pincode_get_count["411021"] == 2

        ndrs = await client.list_open_ndrs("tms_key_1", per_page=2)
        assert [n["ndr_id"] for n in ndrs] == ["N0", "N1", "N2", "N3", "N4"]


@pytest.mark.asyncio
async def test_per_key_rate_limiter_isolates_background_and_eval_keys() -> None:
    """Background polling on one key never starves an eval grader using another key."""
    now_t = [50.0]

    async def fake_sleep(dt: float) -> None:
        now_t[0] += dt

    rl = PerKeyRateLimiter(
        interactive_rpm=26.0,
        interactive_burst=5.0,
        background_rpm=20.0,
        background_burst=3.0,
        clock=lambda: now_t[0],
        sleep=fake_sleep,
    )

    for _ in range(3):
        assert await rl.acquire("tms_bg_key", is_background=True) == 0.0
    wait = await rl.acquire("tms_bg_key", is_background=True)
    assert wait == pytest.approx(3.0, rel=1e-4)

    # Separate eval key gets full burst with 0 wait
    assert await rl.acquire("tms_eval_key", is_background=False) == 0.0
    assert "tms_bg_key" not in rl.tracked_key_hashes()
    assert tenant_hash_for_key("tms_bg_key") in rl.tracked_key_hashes()


@pytest.mark.asyncio
async def test_zero_raw_pii_in_events_and_error_logs(db_session: AsyncSession) -> None:
    """Address line1 and Bearer/API keys must never leak into shipment_events or last_error."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_PII")

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        await execute_tms_write(
            db_session,
            client,
            api_key="tms_super_secret_key",
            awb="DLV_PII",
            ndr_id="NDR107",
            action="address",
            payload={
                "line1": "Flat 704 Secret Residency",
                "landmark": "Behind Secret Mall",
                "city": "Pune",
                "pincode": "411021",
            },
        )

    events = (
        (await db_session.execute(select(ShipmentEvent).where(ShipmentEvent.awb == "DLV_PII")))
        .scalars()
        .all()
    )
    assert len(events) == 2
    for ev in events:
        serialized = str(ev.details)
        assert "Secret Residency" not in serialized
        assert "Secret Mall" not in serialized
        assert "tms_super_secret_key" not in serialized
        assert ev.details.get("pincode") == "411021"


@pytest.mark.asyncio
async def test_neon_cold_wake_db_retry_and_non_retryable_integrity_error() -> None:
    """with_db_retry retries transient OSError up to 3x, but raises IntegrityError immediately."""
    attempts = {"transient": 0, "integrity": 0}

    async def flaky_cold_wake() -> str:
        attempts["transient"] += 1
        if attempts["transient"] < 3:
            raise OSError("Neon compute waking up")
        return "awake"

    assert await with_db_retry(flaky_cold_wake, delays=(0.0, 0.0, 0.0)) == "awake"
    assert attempts["transient"] == 3

    async def dup_key() -> None:
        attempts["integrity"] += 1
        raise IntegrityError("INSERT", {}, Exception("unique violation"))

    with pytest.raises(IntegrityError):
        await with_db_retry(dup_key, delays=(0.0, 0.0, 0.0))
    assert attempts["integrity"] == 1


@pytest.mark.asyncio
async def test_default_brand_seed_and_idempotency_key_stability(db_session: AsyncSession) -> None:
    """Verify default brand_configs seed exists and idempotency key is key-order invariant."""
    brand = (
        await db_session.execute(select(BrandConfig).where(BrandConfig.brand_name == "default"))
    ).scalar_one()
    assert brand.tone == "warm_professional"
    assert brand.max_reminders == 1

    k1 = make_idempotency_key(
        "t1", "DLV1", "NDR1", "reattempt", {"date": "2026-12-26", "slot": "evening"}
    )
    k2 = make_idempotency_key(
        "t1", "DLV1", "NDR1", "reattempt", {"slot": "evening", "date": "2026-12-26"}
    )
    assert k1 == k2 and httpx.codes.OK == 200


@pytest.mark.asyncio
async def test_p1_aba_reattempt_with_nonce_succeeds_and_same_nonce_dedupes(
    db_session: AsyncSession,
) -> None:
    """P1: A->B->A reattempt across confirmation turns (distinct nonces) commits all 3."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_ABA")
    slot_a = {"date": "2026-12-28", "slot": "morning", "note": ""}
    slot_b = {"date": "2026-12-28", "slot": "evening", "note": ""}

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        r1 = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_ABA",
            ndr_id="NDR201",
            action="reattempt",
            payload=slot_a,
            nonce=1,
        )
        r2 = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_ABA",
            ndr_id="NDR201",
            action="reattempt",
            payload=slot_b,
            nonce=2,
        )
        r3 = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_ABA",
            ndr_id="NDR201",
            action="reattempt",
            payload=slot_a,
            nonce=3,
        )
        # Re-submitting the exact same confirmation turn (nonce=3) must still deduplicate!
        r3_dup = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_ABA",
            ndr_id="NDR201",
            action="reattempt",
            payload=slot_a,
            nonce=3,
        )

    assert r1.deduplicated is False and r2.deduplicated is False and r3.deduplicated is False
    assert r3_dup.deduplicated is True
    assert proxy.shipments["DLV_ABA"]["next_attempt"] == {
        "date": "2026-12-28",
        "slot": "morning",
    }
    assert proxy.upstream_mutation_count["DLV_ABA"] == 3


@pytest.mark.asyncio
async def test_p2_address_reconciler_rejects_stale_history_and_substring_match() -> None:
    """P2: Live address dict is authoritative; reject stale timeline history and substrings."""
    stale_history_ship = {
        "address": {"line1": "B Street 9", "pincode": "411021"},
        "timeline": [{"event": "ADDRESS_UPDATED", "detail": "411021 a street 1"}],
    }
    assert (
        shipment_matches_payload(
            stale_history_ship, "address", {"line1": "A Street 1", "pincode": "411021"}
        )
        is False
    )

    substring_ship = {
        "address": {"line1": "112 Main Road", "pincode": "411021"},
        "timeline": [],
    }
    assert (
        shipment_matches_payload(
            substring_ship, "address", {"line1": "12", "pincode": "411021"}
        )
        is False
    )
    assert (
        shipment_matches_payload(
            substring_ship, "address", {"line1": "112  main   road", "pincode": "411021"}
        )
        is True
    )


@pytest.mark.asyncio
async def test_p3_fresh_pending_blocks_second_worker_and_claim_retryable_picks_stale(
    db_session: AsyncSession,
) -> None:
    """P3: Fresh PENDING row raises TMSWriteInFlightError; stale PENDING & UNKNOWN are claimed."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment("DLV_FRESH")
    proxy.seed_shipment("DLV_STALE")
    proxy.seed_shipment("DLV_UNK")

    th = tenant_hash_for_key("tms_key_live")
    now = datetime.now(UTC)

    fresh_payload = {"date": "2026-12-29", "slot": "evening", "note": ""}
    fresh_key = make_idempotency_key(th, "DLV_FRESH", "NDR301", "reattempt", fresh_payload)
    stale_payload = {"date": "2026-12-29", "slot": "morning", "note": ""}
    stale_key = make_idempotency_key(th, "DLV_STALE", "NDR302", "reattempt", stale_payload)
    unk_payload = {"date": "2026-12-29", "slot": "afternoon", "note": ""}
    unk_key = make_idempotency_key(th, "DLV_UNK", "NDR303", "reattempt", unk_payload)

    db_session.add_all(
        [
            TMSWriteIntent(
                idempotency_key=fresh_key,
                tenant_hash=th,
                awb="DLV_FRESH",
                action="reattempt",
                payload=fresh_payload,
                status="PENDING",
                updated_at=now,
            ),
            TMSWriteIntent(
                idempotency_key=stale_key,
                tenant_hash=th,
                awb="DLV_STALE",
                action="reattempt",
                payload=stale_payload,
                status="PENDING",
                updated_at=now - timedelta(seconds=60),
            ),
            TMSWriteIntent(
                idempotency_key=unk_key,
                tenant_hash=th,
                awb="DLV_UNK",
                action="reattempt",
                payload=unk_payload,
                status="UNKNOWN_OUTCOME",
                updated_at=now,
            ),
        ]
    )
    await db_session.commit()

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=proxy.as_transport(),
        sleep=_noop_sleep,
    ) as client:
        # Another worker's fresh PENDING row must NOT be double-POSTed
        with pytest.raises(TMSWriteInFlightError):
            await execute_tms_write(
                db_session,
                client,
                api_key="tms_key_live",
                awb="DLV_FRESH",
                ndr_id="NDR301",
                action="reattempt",
                payload=fresh_payload,
                stale_pending_seconds=30.0,
            )
        assert proxy.post_attempts["DLV_FRESH"] == 0

        # claim_retryable_intents returns stale PENDING + UNKNOWN_OUTCOME, excluding fresh PENDING
        claimed = await claim_retryable_intents(db_session, stale_pending_seconds=30.0, limit=10)
        claimed_keys = {i.idempotency_key for i in claimed}
        assert claimed_keys == {stale_key, unk_key}

        # Retrying the claimed stale PENDING intent succeeds cleanly
        stale_intent = next(i for i in claimed if i.idempotency_key == stale_key)
        res = await retry_write_intent(
            db_session,
            client,
            intent=stale_intent,
            api_key="tms_key_live",
            stale_pending_seconds=30.0,
        )
        assert res.status == "COMMITTED"
        assert proxy.upstream_mutation_count["DLV_STALE"] == 1


@pytest.mark.asyncio
async def test_reattempt_note_and_tms_response_pii_scrubbed_in_db(
    db_session: AsyncSession,
) -> None:
    """Reattempt note is scrubbed pre-POST and intent.tms_response redacts address.line1/phone."""
    proxy = ChaosTMSProxy()
    proxy.seed_shipment(
        "DLV_SCRUB",
        address={"line1": "Flat 999 Private Villa", "city": "Pune", "pincode": "411021"},
    )
    proxy.shipments["DLV_SCRUB"]["phone"] = "9876543210"
    sent_bodies: list[dict[str, object]] = []

    def capturing_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            sent_bodies.append(json.loads(request.read().decode("utf-8")))
        return proxy.handle(request)

    async with TMSClient(
        base_url="https://mock.tms.local",
        transport=httpx.MockTransport(capturing_handler),
        sleep=_noop_sleep,
    ) as client:
        res = await execute_tms_write(
            db_session,
            client,
            api_key="tms_key_live",
            awb="DLV_SCRUB",
            ndr_id="NDR304",
            action="reattempt",
            payload={
                "date": "2026-12-28",
                "slot": "evening",
                "note": "Call 9167021521 Bearer tms_secret999",
            },
        )

    assert len(sent_bodies) == 1
    sent_note = str(sent_bodies[0]["note"])
    assert "9167021521" not in sent_note
    assert "tms_secret999" not in sent_note

    intent = (
        await db_session.execute(
            select(TMSWriteIntent).where(TMSWriteIntent.idempotency_key == res.idempotency_key)
        )
    ).scalar_one()
    stored_resp = intent.tms_response or {}
    assert stored_resp["address"]["line1"] == "[REDACTED]"
    assert stored_resp["phone"] == "[PHONE_REDACTED]"
    assert "Private Villa" not in str(stored_resp)
    assert "9876543210" not in str(stored_resp)


@pytest.mark.asyncio
async def test_rate_limiter_refunds_background_on_cancel_and_evicts_lru_keys() -> None:
    """Cancelling while waiting on master refunds background token; LRU evicts oldest keys."""
    now_t = [100.0]
    master_wait_started = asyncio.Event()
    release_sleep = asyncio.Event()

    async def blocking_sleep(_dt: float) -> None:
        master_wait_started.set()
        await release_sleep.wait()

    rl = PerKeyRateLimiter(
        interactive_rpm=26.0,
        interactive_burst=1.0,
        background_rpm=20.0,
        background_burst=2.0,
        max_keys=2,
        clock=lambda: now_t[0],
        sleep=blocking_sleep,
    )

    # Consume the 1 master burst token with an interactive call (background still has 2.0 tokens)
    assert await rl.acquire("tms_cancel_key", is_background=False) == 0.0
    key_hash = tenant_hash_for_key("tms_cancel_key")
    pair = rl._buckets[key_hash]
    assert pair.background.available_tokens() == pytest.approx(2.0)

    # Background call acquires background (2.0 -> 1.0), then sleeps on master -> cancel it!
    task = asyncio.create_task(rl.acquire("tms_cancel_key", is_background=True))
    await master_wait_started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # Both background and master tokens must be refunded cleanly
    assert pair.background.available_tokens() == pytest.approx(2.0)
    assert pair.master.available_tokens() == pytest.approx(0.0)

    # LRU eviction: max_keys=2 -> acquiring 3 distinct keys evicts the oldest
    rl_lru = PerKeyRateLimiter(max_keys=2, clock=lambda: now_t[0], sleep=_noop_sleep)
    await rl_lru.acquire("tms_k1")
    await rl_lru.acquire("tms_k2")
    await rl_lru.acquire("tms_k1")  # touch k1 so k2 becomes least-recently used
    await rl_lru.acquire("tms_k3")
    tracked = rl_lru.tracked_key_hashes()
    assert len(tracked) == 2
    assert tenant_hash_for_key("tms_k2") not in tracked
    assert set(tracked) == {tenant_hash_for_key("tms_k1"), tenant_hash_for_key("tms_k3")}
