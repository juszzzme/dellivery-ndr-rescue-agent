#!/usr/bin/env python3
"""Read-only profiler for 1797841775583-dellivery_pack_v1.1.zip.

Prints pack documentation (README, client brief, kickoff transcript) and exact
schema/value distributions across ndr_events.jsonl (2,000 rows) and
sample_conversations.jsonl (300 rows) while masking phone numbers in samples.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_ZIP = Path(__file__).resolve().parent.parent / "_local" / "research" / "1797841775583-dellivery_pack_v1.1.zip"
PHONE_RE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")


def mask_pii(obj: Any) -> Any:
    if isinstance(obj, str):
        return PHONE_RE.sub(lambda m: f"{m.group(0)[:4]}****{m.group(0)[-2:]}", obj)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if "phone" in k.lower() and isinstance(v, str) and len(v) >= 6:
                out[k] = f"{v[:4]}****{v[-2:]}"
            else:
                out[k] = mask_pii(v)
        return out
    if isinstance(obj, list):
        return [mask_pii(x) for x in obj]
    return obj


def profile_records(records: list[dict[str, Any]], label: str, fields: list[str], sample_n: int = 3) -> None:
    print(f"\n{'=' * 72}")
    print(f"DATASET: {label} (total rows = {len(records)})")
    print("=" * 72)
    if not records:
        print("EMPTY")
        return

    top_keys: collections.Counter[str] = collections.Counter()
    nested_keys: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    list_lengths: dict[str, collections.Counter[int]] = collections.defaultdict(collections.Counter)

    for row in records:
        for k, v in row.items():
            top_keys[k] += 1
            if isinstance(v, dict):
                for sk in v.keys():
                    nested_keys[k][sk] += 1
            elif isinstance(v, list):
                list_lengths[k][len(v)] += 1

    print("\nTop-level keys:", dict(top_keys))
    for k, counter in nested_keys.items():
        print(f"Nested dict '{k}' keys:", dict(counter))
    for k, counter in list_lengths.items():
        print(f"List '{k}' length distribution:", dict(counter.most_common(10)))

    for field in fields:
        parts = field.split(".")
        counter: collections.Counter[str] = collections.Counter()
        found = False
        for row in records:
            cur: Any = row
            for p in parts:
                if isinstance(cur, dict) and p in cur:
                    cur = cur[p]
                else:
                    cur = "__MISSING__"
                    break
            if cur != "__MISSING__":
                found = True
                counter[str(cur)] += 1
        if found:
            print(f"\nField '{field}' ({len(counter)} distinct):")
            for val, cnt in counter.most_common(20):
                print(f"  - {val}: {cnt}")

    print(f"\nFirst {min(sample_n, len(records))} masked sample records:")
    for i, row in enumerate(records[:sample_n]):
        print(f"\n--- Sample #{i} ---")
        print(json.dumps(mask_pii(row), indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile Dellivery pilot pack zip.")
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP, help="Path to dellivery pack zip")
    parser.add_argument("--skip-docs", action="store_true", help="Skip printing markdown docs")
    args = parser.parse_args()

    if not args.zip.exists():
        raise SystemExit(f"ERROR: Zip file not found at {args.zip}")

    with zipfile.ZipFile(args.zip) as zf:
        print("Archive members:", zf.namelist())

        if not args.skip_docs:
            for doc in ("README.md", "client_brief.md", "kickoff_transcript.md"):
                if doc in zf.namelist():
                    print(f"\n{'#' * 72}\n# {doc}\n{'#' * 72}")
                    print(zf.read(doc).decode("utf-8"))

        ndrs = [
            json.loads(line)
            for line in zf.read("ndr_events.jsonl").decode("utf-8").splitlines()
            if line.strip()
        ]
        convos = [
            json.loads(line)
            for line in zf.read("sample_conversations.jsonl").decode("utf-8").splitlines()
            if line.strip()
        ]

    profile_records(
        ndrs,
        label="ndr_events.jsonl",
        fields=[
            "reason_code",
            "reason",
            "status",
            "payment_mode",
            "brand",
            "attempt_no",
            "attempt_number",
            "customer.preferred_language",
            "preferred_language",
            "language",
            "address.city",
            "city",
        ],
        sample_n=3,
    )

    profile_records(
        convos,
        label="sample_conversations.jsonl",
        fields=[
            "language",
            "reason_code",
            "brand",
            "expected_outcome",
            "outcome",
            "gold.action",
            "gold.slot",
            "gold.must_reject_pincode",
            "category",
            "tag",
            "edge_case",
        ],
        sample_n=5,
    )


if __name__ == "__main__":
    main()
