"""Public Simulator & Sandbox NDR routes (10 RPM/IP, ENABLE_SIMULATOR & Turnstile-gated)."""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agent.orchestrator import Orchestrator
from app.api.deps import DbSession
from app.api.ops_write_routes import get_default_tms_key, load_mutable_conversation
from app.api.schemas import CreateSandboxNDRRequest, SimulateCustomerRequest
from app.api.security import rate_limit_dependency, require_sim_session
from app.tms.client import TMSClient, TMSError

# Realistic Indian e-commerce SKUs used when Mock TMS returns its hardcoded "Kurta" default.
MOCK_SANDBOX_ITEMS: tuple[dict[str, Any], ...] = (
    {"sku": "SBX-01", "name": "Cotton Linen Shirt", "qty": 1},
    {"sku": "SBX-02", "name": "Memory Foam Pillow", "qty": 1},
    {"sku": "SBX-03", "name": "Wireless Earbuds", "qty": 1},
    {"sku": "SBX-04", "name": "Ceramic Coffee Mug Set", "qty": 2},
    {"sku": "SBX-05", "name": "Running Shoes (UK 8)", "qty": 1},
    {"sku": "SBX-06", "name": "Ayurvedic Face Serum", "qty": 1},
    {"sku": "SBX-07", "name": "Leather Laptop Sleeve", "qty": 1},
    {"sku": "SBX-08", "name": "Stainless Steel Flask", "qty": 1},
    {"sku": "SBX-09", "name": "Handloom Bedsheet Set", "qty": 1},
    {"sku": "SBX-10", "name": "Smart Fitness Band", "qty": 1},
    {"sku": "SBX-11", "name": "Canvas Everyday Backpack", "qty": 1},
    {"sku": "SBX-12", "name": "Matte Desk Lamp", "qty": 1},
    {"sku": "SBX-13", "name": "Polarized Sunglasses", "qty": 1},
    {"sku": "SBX-14", "name": "Brass Spice Masala Box", "qty": 1},
    {"sku": "SBX-15", "name": "Yoga Mat (6mm)", "qty": 1},
    {"sku": "SBX-16", "name": "Electric Kettle 1.5L", "qty": 1},
)


def _pick_sandbox_items(raw_items: Any) -> list[dict[str, Any]]:
    """Replace empty or hardcoded Mock TMS 'Kurta' defaults with a random realistic mock item."""
    if not isinstance(raw_items, list) or not raw_items:
        return [dict(secrets.choice(MOCK_SANDBOX_ITEMS))]
    if (
        len(raw_items) == 1
        and isinstance(raw_items[0], dict)
        and str(raw_items[0].get("name", "")).strip().lower() == "kurta"
    ):
        return [dict(secrets.choice(MOCK_SANDBOX_ITEMS))]
    return raw_items


def _require_simulator_enabled(request: Request) -> None:
    if not request.app.state.settings.enable_simulator:
        raise HTTPException(status_code=404, detail="Simulator endpoints disabled")


sim_router = APIRouter(
    prefix="/api",
    tags=["simulator"],
    dependencies=[Depends(_require_simulator_enabled)],
)


@sim_router.post(
    "/conversations/{conversation_id}/simulate-customer",
    dependencies=[
        Depends(rate_limit_dependency("sim")),
        Depends(require_sim_session),
    ],
)
async def simulate_customer_message(
    conversation_id: uuid.UUID,
    req: SimulateCustomerRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    """Run one customer simulator turn through the unified Orchestrator (`sync_writeback=True`)."""
    conv = await load_mutable_conversation(session, conversation_id, lock=False)
    api_key = get_default_tms_key(request)
    orchestrator: Orchestrator = request.app.state.orchestrator
    res = await orchestrator.handle_customer_message(
        session,
        conversation_id=conv.id,
        text=req.text,
        api_key=api_key,
        sync_writeback=True,
    )
    return {
        "conversation_id": str(res.conversation_id),
        "messages": res.messages,
        "fsm_state": res.fsm_state,
        "status": res.status,
        "outcome_action": res.outcome_action,
        "tms_actions_committed": res.tms_actions_committed,
    }


@sim_router.post(
    "/conversations/{conversation_id}/simulate-timeout",
    dependencies=[Depends(rate_limit_dependency("sim"))],
)
async def simulate_no_reply_timeout(
    conversation_id: uuid.UUID,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    """Trigger immediate no-reply reminder or escalation for live walkthroughs."""
    conv = await load_mutable_conversation(session, conversation_id, lock=False)
    orchestrator: Orchestrator = request.app.state.orchestrator
    res = await orchestrator.send_reminder_or_escalate(session, conversation_id=conv.id)
    return {
        "conversation_id": str(res.conversation_id),
        "action": res.action,
        "messages": res.messages,
    }


@sim_router.post(
    "/sandbox/create-ndr",
    dependencies=[
        Depends(rate_limit_dependency("sim")),
        Depends(require_sim_session),
    ],
)
async def create_sandbox_ndr(
    req: CreateSandboxNDRRequest,
    request: Request,
    session: DbSession,
) -> dict[str, Any]:
    """Create a fresh NDR in Mock TMS sandbox and ingest Turn 0 immediately."""
    api_key = get_default_tms_key(request)
    tms_client: TMSClient = request.app.state.tms_client
    orchestrator: Orchestrator = request.app.state.orchestrator

    # Send strictly the 3 TMS-documented fields for POST /v1/sandbox/ndr
    body: dict[str, Any] = {
        "reason_code": req.reason_code,
        "language": req.preferred_language or "hinglish",
        "customer_name": req.customer_name or "Demo Customer",
    }

    try:
        created = await tms_client.create_sandbox_ndr(api_key, body)
    except TMSError as exc:
        raise HTTPException(status_code=502, detail="Failed to create sandbox NDR in TMS") from exc

    ndr_event = dict(created.get("ndr") or created)
    shipment_obj = created.get("shipment") if isinstance(created.get("shipment"), dict) else {}
    if not ndr_event.get("awb") and shipment_obj:
        ndr_event["awb"] = shipment_obj.get("awb")
    raw_items = ndr_event.get("items") or shipment_obj.get("items")
    ndr_event["items"] = _pick_sandbox_items(raw_items)
    ndr_event.setdefault("ndr_id", f"NDR-{ndr_event.get('awb', uuid.uuid4().hex[:8])}")
    ndr_event.setdefault("reason_code", req.reason_code)
    if req.brand and req.brand.strip() and req.brand.strip().lower() != "default":
        ndr_event["brand"] = req.brand.strip()
    else:
        ndr_event.setdefault("brand", "default")
    ndr_event.setdefault("payment_mode", req.payment_mode)

    start_res = await orchestrator.start_conversation(
        session, api_key=api_key, ndr_event=ndr_event, is_eval=False
    )
    return {
        "conversation_id": str(start_res.conversation_id),
        "awb": str(ndr_event.get("awb") or ""),
        "messages": start_res.messages,
    }
