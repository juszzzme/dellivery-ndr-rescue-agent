"""In-memory stateful Chaos Mock TMS `httpx.MockTransport` for Phase 1 chaos tests.

Supports real Dellivery Mock TMS contracts plus injectable fault modes:
- `DROP_AFTER_COMMIT`: commits mutation inside TMS, then raises ReadTimeout/RemoteProtocolError
- `DROP_BEFORE_COMMIT`: raises ReadTimeout on 1st attempt before mutating TMS, succeeds on 2nd
- `RATE_LIMIT_BURST`: returns HTTP 429 with Retry-After (integer seconds or RFC 7231 HTTP-date)
- `RANDOM_500`: returns two HTTP 500s followed by HTTP 200
- `CONFLICT_409_AFTER_COMMIT`: commits mutation inside TMS, returns 409 on client POST
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from enum import StrEnum
from typing import Any

import httpx


class FaultMode(StrEnum):
    NONE = "none"
    DROP_AFTER_COMMIT = "drop_after_commit"
    DROP_BEFORE_COMMIT = "drop_before_commit"
    RATE_LIMIT_BURST_SECONDS = "rate_limit_burst_seconds"
    RATE_LIMIT_BURST_HTTP_DATE = "rate_limit_burst_http_date"
    RANDOM_500 = "random_500"
    CONFLICT_409_AFTER_COMMIT = "conflict_409_after_commit"


@dataclass
class ChaosTMSProxy:
    """Stateful in-memory Mock TMS transport with per-AWB fault injection & call counters."""

    shipments: dict[str, dict[str, Any]] = field(default_factory=dict)
    ndrs: list[dict[str, Any]] = field(default_factory=list)
    pincodes: dict[str, dict[str, Any]] = field(default_factory=dict)
    faults_by_awb: dict[str, FaultMode] = field(default_factory=dict)

    # Telemetry counters for assertions
    post_attempts: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    upstream_mutation_count: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    get_shipment_count: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    pincode_get_count: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    seen_idempotency_keys: dict[str, list[str | None]] = field(
        default_factory=lambda: defaultdict(list)
    )
    _idempotency_cache: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def seed_shipment(
        self,
        awb: str,
        *,
        status: str = "NDR",
        payment_mode: str = "COD",
        next_attempt: dict[str, str] | None = None,
        address: dict[str, str] | None = None,
        opted_out: bool = False,
        timeline: list[dict[str, Any]] | None = None,
    ) -> None:
        self.shipments[awb] = {
            "awb": awb,
            "brand": "Wakefit",
            "status": status,
            "payment_mode": payment_mode,
            "cod_amount": 399 if payment_mode == "COD" else 0,
            "address": address
            or {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"},
            "next_attempt": next_attempt,
            "opted_out": opted_out,
            "timeline": list(timeline or []),
        }

    def set_fault(self, awb: str, mode: FaultMode) -> None:
        self.faults_by_awb[awb] = mode

    def _apply_mutation(self, awb: str, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        ship = self.shipments.setdefault(
            awb,
            {
                "awb": awb,
                "brand": "Wakefit",
                "status": "NDR",
                "payment_mode": "COD",
                "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"},
                "next_attempt": None,
                "opted_out": False,
                "timeline": [],
            },
        )
        self.upstream_mutation_count[awb] += 1
        now_iso = datetime.now(UTC).isoformat()

        if action == "reattempt":
            ship["status"] = "REATTEMPT_SCHEDULED"
            ship["next_attempt"] = {"date": payload["date"], "slot": payload["slot"]}
            ship["timeline"].append(
                {
                    "at": now_iso,
                    "event": "REATTEMPT_SCHEDULED",
                    "detail": f"{payload['date']} {payload['slot']}",
                }
            )
        elif action == "address":
            ship["address"] = {
                "line1": payload["line1"],
                "city": payload.get("city", ship["address"].get("city", "")),
                "pincode": payload["pincode"],
            }
            ship["timeline"].append(
                {
                    "at": now_iso,
                    "event": "ADDRESS_UPDATED",
                    "detail": f"{payload['pincode']} {payload['line1']}",
                }
            )
        elif action == "payment-mode":
            ship["payment_mode"] = "PREPAID_PENDING"
            ship["payment_link"] = f"https://pay.dellivery.example/{awb}"
            ship["timeline"].append(
                {"at": now_iso, "event": "PAYMENT_LINK_SENT", "detail": "prepaid"}
            )
        elif action == "rto":
            ship["status"] = "RTO_CONFIRMED"
            ship["timeline"].append(
                {"at": now_iso, "event": "RTO_CONFIRMED", "detail": payload.get("reason", "")}
            )
        elif action == "opt-out":
            ship["opted_out"] = True
            ship["timeline"].append({"at": now_iso, "event": "OPT_OUT", "detail": "customer_stop"})

        return dict(ship)

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path

        # 1. GET /v1/ndr
        if request.method == "GET" and path == "/v1/ndr":
            page = int(request.url.params.get("page", "1"))
            per_page = int(request.url.params.get("per_page", "50"))
            start = (page - 1) * per_page
            end = start + per_page
            chunk = self.ndrs[start:end]
            next_page = page + 1 if end < len(self.ndrs) else None
            return httpx.Response(
                200,
                json={
                    "data": chunk,
                    "page": page,
                    "per_page": per_page,
                    "total": len(self.ndrs),
                    "next_page": next_page,
                },
            )

        # 2. GET /v1/pincodes/{pin}
        if request.method == "GET" and path.startswith("/v1/pincodes/"):
            pin = path.split("/")[-1]
            self.pincode_get_count[pin] += 1
            data = self.pincodes.get(pin, {"pincode": pin, "valid": True, "serviceable": True})
            return httpx.Response(200, json=data)

        # 3. GET /v1/shipments/{awb}
        if request.method == "GET" and path.startswith("/v1/shipments/"):
            awb = path.split("/")[-1]
            self.get_shipment_count[awb] += 1
            ship = self.shipments.get(awb)
            if ship is None:
                return httpx.Response(
                    404, json={"error": {"code": "NOT_FOUND", "message": f"Unknown AWB {awb}"}}
                )
            return httpx.Response(200, json=ship)

        # 4. POST /v1/shipments/{awb}/{action}
        if request.method == "POST" and path.startswith("/v1/shipments/"):
            parts = path.strip("/").split("/")
            if len(parts) != 4:
                return httpx.Response(404)
            _, _, awb, action = parts
            self.post_attempts[awb] += 1
            attempt = self.post_attempts[awb]
            idem_key = request.headers.get("Idempotency-Key")
            self.seen_idempotency_keys[awb].append(idem_key)

            payload = json.loads(request.read().decode("utf-8") or "{}")

            # Sunday rule matches live Mock TMS probe verbatim
            if action == "reattempt" and payload.get("date") == "2026-12-27":
                return httpx.Response(
                    422,
                    json={"error": {"code": "SUNDAY", "message": "No deliveries on Sunday"}},
                )

            fault = self.faults_by_awb.get(awb, FaultMode.NONE)

            if fault == FaultMode.RATE_LIMIT_BURST_SECONDS and attempt <= 2:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "1"},
                    json={"error": {"code": "RATE_LIMITED", "message": "30 rpm exceeded"}},
                )

            if fault == FaultMode.RATE_LIMIT_BURST_HTTP_DATE and attempt == 1:
                retry_dt = format_datetime(datetime.now(UTC) + timedelta(seconds=1), usegmt=True)
                return httpx.Response(
                    429,
                    headers={"Retry-After": retry_dt},
                    json={"error": {"code": "RATE_LIMITED", "message": "30 rpm exceeded"}},
                )

            if fault == FaultMode.RANDOM_500 and attempt <= 2:
                return httpx.Response(
                    500,
                    json={"error": {"code": "INTERNAL_ERROR", "message": "Transient TMS error"}},
                )

            if fault == FaultMode.DROP_BEFORE_COMMIT and attempt == 1:
                raise httpx.ReadTimeout("TCP connection dropped before reaching TMS")

            # Real TMS deduplicates on (awb, Idempotency-Key) and returns 200 with cached body
            if idem_key and (awb, idem_key) in self._idempotency_cache:
                return httpx.Response(200, json=self._idempotency_cache[(awb, idem_key)])

            result = self._apply_mutation(awb, action, payload)
            if idem_key:
                self._idempotency_cache[(awb, idem_key)] = result

            if fault == FaultMode.DROP_AFTER_COMMIT:
                raise httpx.RemoteProtocolError("Socket closed right after TMS committed!")

            if fault == FaultMode.CONFLICT_409_AFTER_COMMIT and attempt == 1:
                return httpx.Response(
                    409,
                    json={"error": {"code": "CONFLICT", "message": "Concurrent state change"}},
                )

            return httpx.Response(200, json=result)

        return httpx.Response(404)

    def as_transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)
