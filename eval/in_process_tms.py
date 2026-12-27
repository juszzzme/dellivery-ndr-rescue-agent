"""In-process Mock TMS transport for fast, honest 300+25 evaluation through the real TMSClient."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

UNSERVICEABLE_PINS = {"999999", "000000", "111111"}
PIN_CITY_MAP = {
    "560038": "Bengaluru",
    "226010": "Lucknow",
    "122002": "Gurugram",
    "122003": "Gurugram",
    "600002": "Chennai",
    "600006": "Chennai",
    "110016": "Delhi",
    "400013": "Mumbai",
    "411021": "Pune",
    "500032": "Hyderabad",
}


@dataclass
class TMSWriteRecord:
    """Single upstream TMS mutation recorded by the in-process transport."""

    awb: str
    action: str
    payload: dict[str, Any]
    idempotency_key: str


@dataclass
class InProcessMockTMS:
    """Deterministic `httpx.MockTransport` backing the real `TMSClient` + `outbox.py`."""

    shipments: dict[str, dict[str, Any]] = field(default_factory=dict)
    writes: list[TMSWriteRecord] = field(default_factory=list)
    seen_idem_keys: dict[str, dict[str, Any]] = field(default_factory=dict)
    drop_after_commit_awbs: set[str] = field(default_factory=set)
    _dropped_once: set[str] = field(default_factory=set)

    def seed_shipment(
        self,
        *,
        awb: str,
        ndr_id: str,
        brand: str,
        reason_code: str,
        city: str,
        language: str,
        payment_mode: str = "COD",
        customer_name: str = "Aarav Sharma",
        phone: str = "9811223344",
        address_line1: str = "108, Civil Lines",
        pincode: str = "122003",
        courier_remark: str = "Customer unavailable at doorstep",
    ) -> dict[str, Any]:
        ndr_event = {
            "ndr_id": ndr_id,
            "awb": awb,
            "brand": brand,
            "reason_code": reason_code,
            "courier_remark": courier_remark,
            "attempt_no": 1,
            "attempted_at": "2026-12-25T05:30:00Z",
            "payment_mode": payment_mode,
            "cod_amount": 0 if payment_mode == "PREPAID" else 699,
            "customer": {
                "name": customer_name,
                "phone": phone,
                "preferred_language": language,
            },
            "address": {"line1": address_line1, "city": city, "pincode": pincode},
            "items": [{"sku": "SKU1001", "name": "Kurta", "qty": 1}],
        }
        self.shipments[awb] = {
            "awb": awb,
            "status": "NDR",
            "payment_mode": payment_mode,
            "opted_out": False,
            "address": dict(ndr_event["address"]),
            "timeline": [],
            "ndr": ndr_event,
        }
        return ndr_event

    def writes_for(self, awb: str) -> list[TMSWriteRecord]:
        return [w for w in self.writes if w.awb == awb]

    def build_transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle_request)

    def _handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET":
            pin_m = re.fullmatch(r"/v1/pincodes/([^/]+)", path)
            if pin_m:
                return self._handle_pincode(pin_m.group(1))
            ship_m = re.fullmatch(r"/v1/shipments/([^/]+)", path)
            if ship_m:
                ship = self.shipments.get(ship_m.group(1))
                if ship is None:
                    return httpx.Response(404, json={"detail": "Shipment not found"})
                return httpx.Response(200, json=ship)

        if request.method == "POST":
            act_m = re.fullmatch(
                r"/v1/shipments/([^/]+)/(reattempt|address|payment-mode|rto|opt-out)", path
            )
            if act_m:
                awb, action = act_m.group(1), act_m.group(2)
                idem = request.headers.get("Idempotency-Key", "")
                payload = json.loads(request.content.decode("utf-8") or "{}")
                return self._handle_write(awb, action, payload, idem)

        return httpx.Response(404, json={"detail": f"Unhandled mock TMS route: {path}"})

    def _handle_pincode(self, pincode: str) -> httpx.Response:
        if not re.fullmatch(r"\d{6}", pincode) or pincode in UNSERVICEABLE_PINS:
            return httpx.Response(
                200, json={"pincode": pincode, "serviceable": False, "city": None}
            )
        return httpx.Response(
            200,
            json={
                "pincode": pincode,
                "serviceable": True,
                "city": PIN_CITY_MAP.get(pincode, "Gurugram"),
            },
        )

    def _handle_write(
        self, awb: str, action: str, payload: dict[str, Any], idem_key: str
    ) -> httpx.Response:
        ship = self.shipments.get(awb)
        if ship is None:
            return httpx.Response(404, json={"detail": "Shipment not found"})
        if idem_key and idem_key in self.seen_idem_keys:
            return httpx.Response(200, json=self.seen_idem_keys[idem_key])

        self.writes.append(
            TMSWriteRecord(awb=awb, action=action, payload=payload, idempotency_key=idem_key)
        )
        resp: dict[str, Any] = {"awb": awb, "action": action, "status": "ok"}

        if action == "reattempt":
            ship["status"] = "REATTEMPT_SCHEDULED"
            ship["timeline"].append(
                {
                    "event": "REATTEMPT_SCHEDULED",
                    "date": payload.get("date"),
                    "slot": payload.get("slot"),
                }
            )
        elif action == "address":
            ship["address"] = {
                "line1": payload.get("line1", ""),
                "landmark": payload.get("landmark", ""),
                "city": payload.get("city", ""),
                "pincode": payload.get("pincode", ""),
            }
            ship["timeline"].append({"event": "ADDRESS_UPDATED", **ship["address"]})
        elif action == "payment-mode":
            ship["payment_mode"] = "PREPAID_PENDING"
            link = f"https://pay.dellivery.example/{awb}"
            resp["payment_mode"] = "PREPAID_PENDING"
            resp["payment_link"] = link
            ship["timeline"].append({"event": "PAYMENT_MODE_UPDATED", "mode": "prepaid"})
        elif action == "rto":
            ship["status"] = "RTO_CONFIRMED"
            ship["timeline"].append({"event": "RTO_CONFIRMED"})
        elif action == "opt-out":
            ship["opted_out"] = True
            ship["timeline"].append({"event": "OPTED_OUT"})

        if idem_key:
            self.seen_idem_keys[idem_key] = resp

        # Chaos injection: commit upstream, then drop response once to test outbox reconciliation
        if awb in self.drop_after_commit_awbs and awb not in self._dropped_once:
            self._dropped_once.add(awb)
            raise httpx.ReadTimeout("Simulated DROP_AFTER_COMMIT timeout")

        return httpx.Response(200, json=resp)
