"""Idempotency-key builder, PII payload/response scrubbing, and TMS shipment reconciliation."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from app.tms.client import TMSClient
from app.tms.errors import scrub_secrets


def make_idempotency_key(
    tenant_hash: str,
    awb: str,
    ndr_id: str,
    action: str,
    payload: dict[str, Any],
    *,
    nonce: str | int = "",
) -> str:
    """Compute deterministic `dlv-<sha256[:32]>` Idempotency-Key from canonical JSON."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    nonce_str = str(nonce).strip()
    if nonce_str:
        raw = f"{tenant_hash}:{awb}:{ndr_id}:{action}:{nonce_str}:{canonical}".encode()
    else:
        raw = f"{tenant_hash}:{awb}:{ndr_id}:{action}:{canonical}".encode()
    digest = hashlib.sha256(raw).hexdigest()[:32]
    return f"dlv-{digest}"


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def sanitize_payload(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Return a clean copy of payload with secrets/phones scrubbed from `reattempt.note`."""
    clean = dict(payload)
    if action == "reattempt" and isinstance(clean.get("note"), str):
        clean["note"] = scrub_secrets(clean["note"])
    return clean


def scrub_tms_response(value: Any) -> Any:
    """Defense-in-depth PII redaction before persisting `intent.tms_response` to Postgres."""
    if isinstance(value, dict):
        scrubbed: dict[str, Any] = {}
        for key, item in value.items():
            lower_key = str(key).lower()
            if lower_key == "phone":
                scrubbed[key] = "[PHONE_REDACTED]"
            elif lower_key == "address" and isinstance(item, dict):
                addr_copy = scrub_tms_response(item)
                if addr_copy.get("line1"):
                    addr_copy["line1"] = "[REDACTED]"
                if addr_copy.get("landmark"):
                    addr_copy["landmark"] = "[REDACTED]"
                scrubbed[key] = addr_copy
            else:
                scrubbed[key] = scrub_tms_response(item)
        return scrubbed
    if isinstance(value, list):
        return [scrub_tms_response(item) for item in value]
    if isinstance(value, str):
        return scrub_secrets(value)
    return value


def safe_event_details(
    *,
    action: str,
    idempotency_key: str,
    intent_id: uuid.UUID,
    payload: dict[str, Any],
    attempts: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build PII-free metadata for `shipment_events.details` (never raw address/phone)."""
    details: dict[str, Any] = {
        "action": action,
        "idempotency_key": idempotency_key,
        "intent_id": str(intent_id),
        "attempts": attempts,
    }
    if action == "reattempt":
        details["date"] = payload.get("date")
        details["slot"] = payload.get("slot")
    elif action == "address":
        details["pincode"] = payload.get("pincode")
        if payload.get("city"):
            details["city"] = payload.get("city")
    elif action == "payment-mode":
        details["mode"] = payload.get("mode")
    elif action == "rto":
        details["reason"] = scrub_secrets(str(payload.get("reason") or ""))[:120]

    if extra:
        details.update(extra)
    return details


def shipment_matches_payload(
    shipment: dict[str, Any],
    action: str,
    payload: dict[str, Any],
) -> bool:
    """Return True iff live TMS shipment state proves this exact mutation committed."""
    timeline = shipment.get("timeline")
    timeline_entries = timeline if isinstance(timeline, list) else []

    if action == "reattempt":
        target_date = str(payload.get("date") or "").strip()
        target_slot = _norm_text(payload.get("slot"))
        if not target_date or not target_slot:
            return False

        next_attempt = shipment.get("next_attempt")
        if isinstance(next_attempt, dict):
            return (
                str(next_attempt.get("date") or "").strip() == target_date
                and _norm_text(next_attempt.get("slot")) == target_slot
            )
        for entry in reversed(timeline_entries):
            if (
                isinstance(entry, dict)
                and str(entry.get("event") or "").upper() == "REATTEMPT_SCHEDULED"
            ):
                detail = _norm_text(entry.get("detail"))
                if target_date.lower() in detail and target_slot in detail:
                    return True
        return False

    if action == "address":
        target_pin = _norm_text(payload.get("pincode"))
        target_line1 = _norm_text(payload.get("line1"))
        if not target_pin or not target_line1:
            return False

        addr = shipment.get("address")
        if isinstance(addr, dict):
            return (
                _norm_text(addr.get("pincode")) == target_pin
                and _norm_text(addr.get("line1")) == target_line1
            )
        for entry in reversed(timeline_entries):
            if isinstance(entry, dict) and "ADDRESS" in str(entry.get("event") or "").upper():
                if _norm_text(entry.get("detail")) == f"{target_pin} {target_line1}":
                    return True
        return False

    if action == "payment-mode":
        mode = str(shipment.get("payment_mode") or "").upper()
        if mode in {"PREPAID", "PREPAID_PENDING"} or bool(shipment.get("payment_link")):
            return True
        return any(
            isinstance(e, dict)
            and any(k in str(e.get("event") or "").upper() for k in ("PREPAID", "PAYMENT"))
            for e in reversed(timeline_entries)
        )

    if action == "rto":
        if str(shipment.get("status") or "").upper() in {"RTO", "RTO_CONFIRMED", "RTO_INITIATED"}:
            return True
        return any(
            isinstance(e, dict) and "RTO" in str(e.get("event") or "").upper()
            for e in reversed(timeline_entries)
        )

    if action == "opt-out":
        if shipment.get("opted_out") is True:
            return True
        return any(
            isinstance(e, dict)
            and any(k in str(e.get("event") or "").upper() for k in ("OPT_OUT", "OPT-OUT"))
            for e in reversed(timeline_entries)
        )

    return False


async def reconcile_via_shipment_get(
    tms_client: TMSClient,
    *,
    api_key: str,
    awb: str,
    action: str,
    payload: dict[str, Any],
    is_background: bool = False,
) -> tuple[bool, dict[str, Any]]:
    """Query `GET /v1/shipments/{awb}` and check if this exact mutation already committed."""
    shipment = await tms_client.get_shipment(api_key, awb, is_background=is_background)
    return shipment_matches_payload(shipment, action, payload), shipment
