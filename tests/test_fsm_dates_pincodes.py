"""Phase 2 IST/Sunday dates, pincode gate, flexible Indian addresses, multilingual & FSM tests."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agent.dates import (
    parse_relative_date_and_slot,
    valid_reattempt_dates,
    validate_reattempt_date,
)
from app.agent.language import detect_language
from app.agent.orchestrator import Orchestrator
from app.agent.templates import render_turn0
from app.db.models import Base
from app.llm import LLMRouter, SarvamProvider
from app.tms.client import TMSClient
from app.tms.rate_limiter import PerKeyRateLimiter


async def _make_session_factory() -> tuple[Any, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


def _ndr(
    *,
    awb: str,
    ndr_id: str,
    reason_code: str,
    payment_mode: str = "COD",
    preferred_language: str | None = "en",
) -> dict[str, Any]:
    return {
        "ndr_id": ndr_id,
        "awb": awb,
        "brand": "Bewakoof",
        "reason_code": reason_code,
        "courier_remark": "Attempt failed",
        "attempt_no": 1,
        "attempted_at": "2026-12-25T08:00:00Z",
        "payment_mode": payment_mode,
        "cod_amount": 599,
        "customer": {
            "name": "Aarav Verma",
            "phone": "9123456789",
            "preferred_language": preferred_language,
        },
        "address": {"line1": "12 MG Road", "city": "Pune", "pincode": "411021"},
        "items": [{"sku": "SKU1", "name": "T-Shirt", "qty": 1}],
    }


def test_sunday_27_dec_2026_ist_window_and_relative_parsing() -> None:
    sun = date(2026, 12, 27)
    assert valid_reattempt_dates(sun) == [
        date(2026, 12, 28),
        date(2026, 12, 29),
        date(2026, 12, 30),
    ]

    # Fri 25 Dec + parso (2) = Sun 27 Dec -> rejected, proposes Mon 28 Dec
    fri = date(2026, 12, 25)
    rel = parse_relative_date_and_slot("parso shaam bhej do", today=fri)
    assert rel.resolved_date == sun and rel.slot == "evening"
    v = validate_reattempt_date(sun, today=fri)
    assert (
        not v.is_valid
        and v.reason == "sunday_not_allowed"
        and v.suggested_date == date(2026, 12, 28)
    )

    # Tamil day-after-tomorrow ("நாளை மறுநாள்") must parse as +2, NOT +1!
    ta_rel = parse_relative_date_and_slot("நாளை மறுநாள் காலை", today=fri)
    assert ta_rel.date_offset == 2 and ta_rel.slot == "morning"


def test_multilingual_detection_and_prepaid_turn0_guard() -> None:
    assert detect_language("என் முகவரி Flat 302, Anna Nagar, Chennai 600040") == "ta"
    assert detect_language("कल शाम को भेज दो") == "hi"
    assert detect_language("411021", fallback_lang="hi") == "hi"
    assert detect_language("kal shaam bhej do") == "hinglish"
    assert detect_language("STOP", fallback_lang="ta") == "ta"
    assert detect_language("STOP", fallback_lang="hi") == "hi"
    assert detect_language("STOP", fallback_lang="en") == "en"

    prepaid_turn0 = render_turn0(
        lang="en",
        first_name="Aarav",
        brand="Bewakoof",
        items=[{"name": "T-Shirt", "qty": 1}],
        reason_code="COD_NOT_READY",
        attempt_no=1,
        payment_mode="PREPAID",
        allowed_actions=["reattempt", "address", "prepaid", "rto"],
    )
    assert "Prepaid" not in prepaid_turn0


async def test_reattempt_confirmation_gate_and_mid_confirmation_correction() -> None:
    engine, Session = await _make_session_factory()
    tms_writes: list[tuple[str, dict[str, Any]]] = []

    def tms_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            tms_writes.append((req.url.path, json.loads(req.content.decode())))
        return httpx.Response(200, json={"ok": True})

    step = {"n": 0}

    def llm_handler(req: httpx.Request) -> httpx.Response:
        step["n"] += 1
        if step["n"] == 1:
            out = {
                "intent": "provide_slot",
                "detected_language": "hinglish",
                "date_offset": 1,
                "slot": "evening",
                "confidence": 0.95,
            }
        elif step["n"] == 2:
            out = {
                "intent": "confirm_no_or_correct",
                "detected_language": "en",
                "explicit_date": "2026-12-28",
                "slot": "morning",
                "confidence": 0.92,
            }
        else:
            out = {
                "intent": "confirm_yes",
                "detected_language": "hinglish",
                "confidence": 0.98,
            }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(out)}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            },
        )

    async with (
        httpx.AsyncClient(
            base_url="https://mock.tms", transport=httpx.MockTransport(tms_handler)
        ) as tms_http,
        httpx.AsyncClient(transport=httpx.MockTransport(llm_handler)) as llm_http,
    ):
        orch = Orchestrator(
            tms_client=TMSClient(
                base_url="https://mock.tms",
                rate_limiter=PerKeyRateLimiter(),
                http_client=tms_http,
            ),
            llm_router=LLMRouter(
                primary=SarvamProvider(api_key="sk_test", http_client=llm_http)
            ),
        )
        async with Session() as session:
            s = await orch.start_conversation(
                session,
                api_key="tms_k1",
                ndr_event=_ndr(
                    awb="DLVSLOT1",
                    ndr_id="NDRSLOT1",
                    reason_code="CUSTOMER_NOT_REACHABLE",
                ),
            )
            # Turn 1: "kal shaam" -> AWAITING_CONFIRMATION (0 TMS writes yet!)
            r1 = await orch.handle_customer_message(
                session,
                conversation_id=s.conversation_id,
                text="kal shaam bhej do",
                api_key="tms_k1",
                today_override=date(2026, 12, 25),
            )
            assert r1.fsm_state == "AWAITING_CONFIRMATION"
            assert tms_writes == []

            # Turn 2: Mid-confirmation correction -> updates to Mon 28 Dec morning & re-confirms!
            r2 = await orch.handle_customer_message(
                session,
                conversation_id=s.conversation_id,
                text="No, 2026-12-28 morning instead",
                api_key="tms_k1",
                today_override=date(2026, 12, 25),
            )
            assert r2.fsm_state == "AWAITING_CONFIRMATION"
            assert "2026-12-28" in r2.messages[0]["text"]
            assert tms_writes == []

            # Turn 3: Explicit confirm -> commits strictly 1 TMS reattempt!
            r3 = await orch.handle_customer_message(
                session,
                conversation_id=s.conversation_id,
                text="Haan sahi hai",
                api_key="tms_k1",
                today_override=date(2026, 12, 25),
            )
            assert r3.fsm_state == "RESOLVED"
            assert len(tms_writes) == 1
            assert tms_writes[0][1]["date"] == "2026-12-28"
            assert tms_writes[0][1]["slot"] == "morning"

    await engine.dispose()


async def test_flexible_indian_addresses_pincode_gate_and_vague_escalation() -> None:
    engine, Session = await _make_session_factory()
    tms_writes: list[tuple[str, dict[str, Any]]] = []

    def tms_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET" and "/v1/pincodes/" in req.url.path:
            pin = req.url.path.rsplit("/", 1)[-1]
            if pin == "999999":
                return httpx.Response(
                    200, json={"pincode": pin, "valid": True, "serviceable": False}
                )
            return httpx.Response(
                200,
                json={
                    "pincode": pin,
                    "valid": True,
                    "serviceable": True,
                    "city": "Chennai",
                },
            )
        if req.method == "POST":
            tms_writes.append((req.url.path, json.loads(req.content.decode())))
        return httpx.Response(200, json={"ok": True})

    llm_responses: list[dict[str, Any]] = [
        # Test 1: Self-locating college address without flat number
        {
            "intent": "provide_address",
            "detected_language": "en",
            "address_line1": "IIT Madras Main Gate",
            "pincode_raw": "600036",
            "confidence": 0.95,
        },
        # Test 2: 5-digit typo -> unserviceable 6-digit -> vague line1 -> ESCALATED_HUMAN
        {
            "intent": "provide_address",
            "detected_language": "en",
            "address_line1": "Pune",
            "pincode_raw": "41102",
            "confidence": 0.8,
        },
        {
            "intent": "provide_address",
            "detected_language": "en",
            "address_line1": "Pune",
            "pincode_raw": "999999",
            "confidence": 0.8,
        },
        {
            "intent": "provide_address",
            "detected_language": "en",
            "address_line1": "Pune",
            "pincode_raw": "411021",
            "confidence": 0.8,
        },
        {
            "intent": "provide_address",
            "detected_language": "en",
            "address_line1": "just call me when you reach",
            "confidence": 0.8,
        },
    ]

    def llm_handler(req: httpx.Request) -> httpx.Response:
        out = llm_responses.pop(0)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(out)}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            },
        )

    async with (
        httpx.AsyncClient(
            base_url="https://mock.tms", transport=httpx.MockTransport(tms_handler)
        ) as tms_http,
        httpx.AsyncClient(transport=httpx.MockTransport(llm_handler)) as llm_http,
    ):
        orch = Orchestrator(
            tms_client=TMSClient(
                base_url="https://mock.tms",
                rate_limiter=PerKeyRateLimiter(),
                http_client=tms_http,
            ),
            llm_router=LLMRouter(
                primary=SarvamProvider(api_key="sk_test", http_client=llm_http)
            ),
        )
        async with Session() as session:
            # 1. Self-locating college address (no flat number, no separate landmark nag!)
            s1 = await orch.start_conversation(
                session,
                api_key="tms_k1",
                ndr_event=_ndr(
                    awb="DLVCOL1", ndr_id="NDRCOL1", reason_code="ADDRESS_ISSUE"
                ),
            )
            r_col = await orch.handle_customer_message(
                session,
                conversation_id=s1.conversation_id,
                text="IIT Madras Main Gate, 600036",
                api_key="tms_k1",
            )
            assert r_col.fsm_state == "AWAITING_CONFIRMATION"
            assert "IIT Madras Main Gate" in r_col.messages[0]["text"]

            # 2. 5-digit typo -> unserviceable -> vague reprompt -> ESCALATED_HUMAN (0 TMS writes!)
            s2 = await orch.start_conversation(
                session,
                api_key="tms_k1",
                ndr_event=_ndr(
                    awb="DLVVAG1", ndr_id="NDRVAG1", reason_code="ADDRESS_ISSUE"
                ),
            )
            r_pin5 = await orch.handle_customer_message(
                session,
                conversation_id=s2.conversation_id,
                text="Pune 41102",
                api_key="tms_k1",
            )
            assert (
                r_pin5.fsm_state == "COLLECTING_ADDRESS"
                and "6-digit" in r_pin5.messages[0]["text"]
            )

            r_unserv = await orch.handle_customer_message(
                session,
                conversation_id=s2.conversation_id,
                text="Pune 999999",
                api_key="tms_k1",
            )
            assert (
                r_unserv.fsm_state == "COLLECTING_ADDRESS"
                and "999999" in r_unserv.messages[0]["text"]
            )

            r_vague1 = await orch.handle_customer_message(
                session,
                conversation_id=s2.conversation_id,
                text="Pune 411021",
                api_key="tms_k1",
            )
            assert r_vague1.fsm_state == "COLLECTING_ADDRESS"

            r_vague2 = await orch.handle_customer_message(
                session,
                conversation_id=s2.conversation_id,
                text="just call me when you reach",
                api_key="tms_k1",
            )
            assert r_vague2.fsm_state == "ESCALATED_HUMAN"
            assert tms_writes == []

            # 3. No-reply reminder cap: 1st timeout -> reminder; 2nd timeout -> escalated
            s3 = await orch.start_conversation(
                session,
                api_key="tms_k1",
                ndr_event=_ndr(
                    awb="DLVREM1",
                    ndr_id="NDRREM1",
                    reason_code="CUSTOMER_NOT_REACHABLE",
                ),
            )
            rem1 = await orch.send_reminder_or_escalate(
                session, conversation_id=s3.conversation_id
            )
            assert rem1.action == "reminder_sent"
            rem2 = await orch.send_reminder_or_escalate(
                session, conversation_id=s3.conversation_id
            )
            assert rem2.action == "escalated"

    await engine.dispose()


async def test_audit_sunday_one_turn_confirm_missing_pin_and_landmark_detokenize() -> (
    None
):
    engine, Session = await _make_session_factory()
    tms_writes: list[tuple[str, dict[str, Any]]] = []

    def tms_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET" and "/v1/pincodes/" in req.url.path:
            return httpx.Response(
                200,
                json={
                    "pincode": "600036",
                    "valid": True,
                    "serviceable": True,
                    "city": "Chennai",
                },
            )
        if req.method == "POST":
            tms_writes.append((req.url.path, json.loads(req.content.decode())))
        return httpx.Response(200, json={"ok": True})

    llm_queue: list[dict[str, Any]] = [
        {
            "intent": "provide_slot",
            "detected_language": "hinglish",
            "date_offset": 2,
            "slot": "evening",
            "confidence": 0.95,
        },
        {
            "intent": "provide_address",
            "detected_language": "en",
            "address_line1": "[UNIT_1], [UNIT_2], VIT Campus",
            "landmark": "[UNIT_3]",
            "confidence": 0.94,
        },
        {
            "intent": "provide_address",
            "detected_language": "en",
            "pincode_raw": "600036",
            "confidence": 0.95,
        },
    ]

    def llm_handler(req: httpx.Request) -> httpx.Response:
        out = llm_queue.pop(0)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(out)}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            },
        )

    async with (
        httpx.AsyncClient(
            base_url="https://mock.tms", transport=httpx.MockTransport(tms_handler)
        ) as tms_http,
        httpx.AsyncClient(transport=httpx.MockTransport(llm_handler)) as llm_http,
    ):
        orch = Orchestrator(
            tms_client=TMSClient(
                base_url="https://mock.tms",
                rate_limiter=PerKeyRateLimiter(),
                http_client=tms_http,
            ),
            llm_router=LLMRouter(
                primary=SarvamProvider(api_key="sk_test", http_client=llm_http)
            ),
        )
        async with Session() as session:
            # 1. Sunday -> proposes Monday in AWAITING_CONFIRMATION -> single "Haan" commits!
            s_sun = await orch.start_conversation(
                session,
                api_key="tms_k1",
                ndr_event=_ndr(
                    awb="DLVSUN1",
                    ndr_id="NDRSUN1",
                    reason_code="CUSTOMER_NOT_REACHABLE",
                ),
            )
            r_sun = await orch.handle_customer_message(
                session,
                conversation_id=s_sun.conversation_id,
                text="parso shaam bhej do",
                api_key="tms_k1",
                today_override=date(2026, 12, 25),
            )
            assert r_sun.fsm_state == "AWAITING_CONFIRMATION"
            assert "2026-12-28" in r_sun.messages[0]["text"]

            r_yes = await orch.handle_customer_message(
                session,
                conversation_id=s_sun.conversation_id,
                text="Haan",
                api_key="tms_k1",
                today_override=date(2026, 12, 25),
            )
            assert r_yes.fsm_state == "RESOLVED"
            assert tms_writes[-1][1]["date"] == "2026-12-28"

            # 2. Missing pincode prompt + landmark detokenization (no [UNIT_n] in echo or TMS!)
            s_addr = await orch.start_conversation(
                session,
                api_key="tms_k1",
                ndr_event=_ndr(
                    awb="DLVDETOK1", ndr_id="NDRDETOK1", reason_code="ADDRESS_ISSUE"
                ),
            )
            r_nopin = await orch.handle_customer_message(
                session,
                conversation_id=s_addr.conversation_id,
                text="Room 204, Hostel Block B, VIT Campus, near Gate 2",
                api_key="tms_k1",
            )
            assert "missing" not in r_nopin.messages[0]["text"].lower()
            assert "6-digit" in r_nopin.messages[0]["text"]

            r_pin = await orch.handle_customer_message(
                session,
                conversation_id=s_addr.conversation_id,
                text="600036",
                api_key="tms_k1",
            )
            assert r_pin.fsm_state == "AWAITING_CONFIRMATION"
            assert "[UNIT_" not in r_pin.messages[0]["text"]
            assert "Room 204" in r_pin.messages[0]["text"]
            assert "Gate 2" in r_pin.messages[0]["text"]

            r_ok = await orch.handle_customer_message(
                session,
                conversation_id=s_addr.conversation_id,
                text="Yes",
                api_key="tms_k1",
            )
            assert r_ok.fsm_state == "RESOLVED"
            addr_payload = tms_writes[-1][1]
            assert "[UNIT_" not in json.dumps(addr_payload)
            assert "Room 204" in addr_payload["line1"]
            assert "Gate 2" in addr_payload["landmark"]

    await engine.dispose()
