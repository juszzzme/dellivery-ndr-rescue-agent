#!/usr/bin/env python3
"""Live schema & behavior probe for the Dellivery Mock TMS Sandbox.

Verifies real JSON response payloads, pagination fields, pincode city field,
Sunday 2026-12-27 validation error shape, Idempotency-Key duplicate behavior
(200 vs 409), and /payment-mode response before writing backend code.

Always redacts API keys from stdout.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

BASE_URL = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
IST = ZoneInfo("Asia/Kolkata")


def request_json(
    method: str,
    path: str,
    api_key: str | None = None,
    body: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
    retries: int = 5,
) -> tuple[int, dict[str, str], Any]:
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if extra_headers:
        headers.update(extra_headers)

    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw) if raw else None
                return resp.status, dict(resp.headers.items()), parsed
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else raw
            except json.JSONDecodeError:
                parsed = raw
            if exc.code == 429:
                wait_s = float(exc.headers.get("Retry-After", "2"))
                time.sleep(min(wait_s + 0.3, 10.0))
                continue
            if exc.code >= 500 and attempt < retries - 1:
                time.sleep(0.5 * (2**attempt))
                continue
            return exc.code, dict(exc.headers.items()), parsed
        except urllib.error.URLError as exc:
            if attempt < retries - 1:
                time.sleep(0.5 * (2**attempt))
                continue
            return 0, {}, {"network_error": str(exc)}
    return 0, {}, {"error": "exhausted_retries"}


def next_valid_non_sunday_ist() -> str:
    today = date.today()
    # Use IST today explicitly
    from datetime import datetime

    today_ist = datetime.now(IST).date()
    for offset in range(1, 4):
        cand = today_ist + timedelta(days=offset)
        if cand.weekday() != 6:
            return cand.isoformat()
    return (today + timedelta(days=1)).isoformat()


def pretty(title: str, status: int, data: Any) -> None:
    print(f"\n{'=' * 72}")
    print(f"PROBE: {title} -> HTTP {status}")
    print("=" * 72)
    print(json.dumps(data, indent=2, ensure_ascii=False) if isinstance(data, (dict, list)) else str(data))


def main() -> None:
    api_key = os.getenv("TMS_API_KEY", "").strip()
    if not api_key:
        status, _, tenant = request_json("POST", "/v1/sandbox/tenants", body={"name": f"probe-{uuid.uuid4().hex[:6]}"})
        redacted = dict(tenant) if isinstance(tenant, dict) else tenant
        if isinstance(redacted, dict):
            for k in list(redacted.keys()):
                if "key" in k.lower() or "token" in k.lower():
                    api_key = str(redacted[k])
                    redacted[k] = f"{api_key[:6]}...REDACTED"
        pretty("POST /v1/sandbox/tenants (ephemeral probe tenant)", status, redacted)
        if not api_key:
            raise SystemExit("ERROR: Could not extract api_key from /v1/sandbox/tenants response.")
    else:
        print(f"Using TMS_API_KEY from environment ({api_key[:6]}...REDACTED)")

    # 1. GET paginated open NDRs
    s1, _, d1 = request_json("GET", "/v1/ndr?status=open&page=1&per_page=2", api_key=api_key)
    pretty("GET /v1/ndr?status=open&page=1&per_page=2", s1, d1)

    # 2. Create fresh sandbox NDR for safe write testing
    s2, _, ndr1 = request_json(
        "POST",
        "/v1/sandbox/ndr",
        api_key=api_key,
        body={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "hinglish", "customer_name": "Probe User"},
    )
    pretty("POST /v1/sandbox/ndr (reattempt test)", s2, ndr1)
    awb1 = (ndr1 or {}).get("awb") or (ndr1 or {}).get("shipment", {}).get("awb") if isinstance(ndr1, dict) else None

    # 3. GET shipment + timeline
    if awb1:
        s3, _, ship1 = request_json("GET", f"/v1/shipments/{awb1}", api_key=api_key)
        pretty(f"GET /v1/shipments/{awb1} (before writes)", s3, ship1)

    # 4. Pincode checks (valid + invalid)
    for pin in ("411021", "999999"):
        sp, _, dp = request_json("GET", f"/v1/pincodes/{pin}", api_key=api_key)
        pretty(f"GET /v1/pincodes/{pin}", sp, dp)

    # 5. Sunday 2026-12-27 validation probe + Idempotency-Key duplicate probe
    if awb1:
        ssun, _, dsun = request_json(
            "POST",
            f"/v1/shipments/{awb1}/reattempt",
            api_key=api_key,
            body={"date": "2026-12-27", "slot": "evening", "note": "Sunday probe"},
            extra_headers={"Idempotency-Key": f"probe-sun-{uuid.uuid4().hex[:8]}"},
        )
        pretty(f"POST /v1/shipments/{awb1}/reattempt (Sunday 2026-12-27 test)", ssun, dsun)

        valid_date = next_valid_non_sunday_ist()
        idem_key = f"probe-idem-{uuid.uuid4().hex[:12]}"
        payload = {"date": valid_date, "slot": "evening", "note": "Idempotency probe"}
        sr1, _, dr1 = request_json(
            "POST",
            f"/v1/shipments/{awb1}/reattempt",
            api_key=api_key,
            body=payload,
            extra_headers={"Idempotency-Key": idem_key},
        )
        pretty(f"POST /reattempt #1 (valid date={valid_date}, Idempotency-Key={idem_key})", sr1, dr1)

        sr2, _, dr2 = request_json(
            "POST",
            f"/v1/shipments/{awb1}/reattempt",
            api_key=api_key,
            body=payload,
            extra_headers={"Idempotency-Key": idem_key},
        )
        pretty(f"POST /reattempt #2 (DUPLICATE Idempotency-Key={idem_key} — check 200 vs 409)", sr2, dr2)

        s3b, _, ship1_after = request_json("GET", f"/v1/shipments/{awb1}", api_key=api_key)
        pretty(f"GET /v1/shipments/{awb1} (AFTER reattempt — check timeline schema)", s3b, ship1_after)

    # 6. Payment-mode prepaid probe on a second fresh NDR
    s_ndr2, _, ndr2 = request_json(
        "POST",
        "/v1/sandbox/ndr",
        api_key=api_key,
        body={"reason_code": "COD_NOT_READY", "language": "en", "customer_name": "Probe Prepaid"},
    )
    awb2 = (ndr2 or {}).get("awb") or (ndr2 or {}).get("shipment", {}).get("awb") if isinstance(ndr2, dict) else None
    if awb2:
        spm, _, dpm = request_json(
            "POST",
            f"/v1/shipments/{awb2}/payment-mode",
            api_key=api_key,
            body={"mode": "prepaid"},
            extra_headers={"Idempotency-Key": f"probe-pm-{uuid.uuid4().hex[:8]}"},
        )
        pretty(f"POST /v1/shipments/{awb2}/payment-mode", spm, dpm)


if __name__ == "__main__":
    main()
