#!/usr/bin/env python3
"""G1 Automated Evaluation Runner (`eval/run_eval.py`) using the real production Orchestrator."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.orchestrator import Orchestrator  # noqa: E402
from app.db.models import Base, BrandConfig, Conversation, LLMUsageLog  # noqa: E402
from app.safety.pii import install_pii_log_filter  # noqa: E402
from app.tms.client import TMSClient  # noqa: E402
from eval.in_process_tms import InProcessMockTMS  # noqa: E402
from eval.mock_llm import build_eval_router  # noqa: E402
from eval.report import build_report_markdown, write_report  # noqa: E402
from eval.scoring import RowResult, score_row  # noqa: E402

DEFAULT_PACK_ZIP = ROOT_DIR / "_local" / "research" / "1797841775583-dellivery_pack_v1.1.zip"
DEFAULT_ADV_PATH = ROOT_DIR / "tests" / "adversarial_hidden.jsonl"
DEFAULT_REPORT_PATH = ROOT_DIR / "eval" / "REPORT.md"
TRACES_DIR = ROOT_DIR / "_local" / "eval_traces"


class _LogCaptureHandler(logging.Handler):
    def __init__(self, sink: list[str]) -> None:
        super().__init__()
        self._sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        self._sink.append(self.format(record))


def load_pilot_rows(pack_zip: Path, dataset_jsonl: Path | None) -> list[dict[str, Any]]:
    if dataset_jsonl and dataset_jsonl.exists():
        return [
            json.loads(line)
            for line in dataset_jsonl.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    if pack_zip.exists():
        with zipfile.ZipFile(pack_zip, "r") as zf:
            raw = zf.read("sample_conversations.jsonl").decode("utf-8")
            return [json.loads(line) for line in raw.splitlines() if line.strip()]
    raise FileNotFoundError(
        f"Could not locate sample_conversations.jsonl at {dataset_jsonl or pack_zip}"
    )


def load_adversarial_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _stratified_sample(rows: list[dict[str, Any]], total: int) -> list[dict[str, Any]]:
    per_lang = max(1, total // 4)
    picked: list[dict[str, Any]] = []
    for lang in ("en", "hinglish", "hi", "ta"):
        picked.extend([r for r in rows if r.get("language") == lang][:per_lang])
    return picked[:total]


async def _run_single_row(
    row: dict[str, Any],
    *,
    dataset: str,
    mode: str,
    provider: str,
    allow_fallback: bool,
    gemini_model: str | None,
    default_freeze_date: date,
) -> RowResult:
    row_id = str(row.get("conversation_id") or "ROW")
    awb = f"DLVEVAL{row_id}"
    ndr_id = f"NDREVAL{row_id}"
    api_key = f"sk_eval_{row_id}"
    freeze_date = (
        date.fromisoformat(row["freeze_date"]) if row.get("freeze_date") else default_freeze_date
    )

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    mock_tms = InProcessMockTMS()
    if row.get("chaos_drop_once"):
        mock_tms.drop_after_commit_awbs.add(awb)

    surname = str(row.get("customer_surname") or "Sharma")
    ndr_event = mock_tms.seed_shipment(
        awb=awb,
        ndr_id=ndr_id,
        brand=str(row.get("brand") or "Wakefit"),
        reason_code=str(row.get("reason_code") or "CUSTOMER_NOT_REACHABLE"),
        city=str(row.get("city") or "Gurugram"),
        language=str(row.get("language") or "en"),
        payment_mode=str(row.get("payment_mode") or "COD"),
        customer_name=f"Aarav {surname}",
        address_line1=str(row.get("stored_address_line1") or "108, Civil Lines"),
        courier_remark=str(row.get("courier_remark") or "Customer unavailable"),
    )

    captured_prompts: list[str] = []
    captured_logs: list[str] = []
    log_handler = _LogCaptureHandler(captured_logs)
    root_logger = logging.getLogger()
    root_logger.addHandler(log_handler)

    router = build_eval_router(
        mode, provider, captured_prompts, allow_fallback=allow_fallback, gemini_model=gemini_model
    )
    tms_client = TMSClient(transport=mock_tms.build_transport(), max_attempts=3)
    orch = Orchestrator(tms_client=tms_client, llm_router=router)

    bot_replies: list[str] = []
    turn_replies: list[list[str]] = []
    latencies_ms: list[int] = []
    final_status = "open"
    final_fsm_state = "OPEN_NDR"
    cost_inr = 0.0

    try:
        async with session_factory() as session:
            if row.get("brand_allowed_actions"):
                session.add(
                    BrandConfig(
                        brand_name=str(row["brand"]),
                        allowed_actions=list(row["brand_allowed_actions"]),
                    )
                )
                await session.commit()

            start_res = await orch.start_conversation(
                session, api_key=api_key, ndr_event=ndr_event, is_eval=True
            )
            conv_id = start_res.conversation_id
            if row.get("pre_takeover"):
                conv_obj = await session.get(Conversation, conv_id)
                if conv_obj is not None:
                    conv_obj.owner = "human"
                    await session.commit()

            turns: list[str] = list(row.get("customer_turns") or [])
            if not turns:
                rem1 = await orch.send_reminder_or_escalate(
                    session, conversation_id=conv_id, allow_eval=True
                )
                rem2 = await orch.send_reminder_or_escalate(
                    session, conversation_id=conv_id, allow_eval=True
                )
                bot_replies.extend(str(m.get("text") or "") for m in rem1.messages + rem2.messages)
                final_status = "escalated" if rem2.action == "escalated" else "open"
                final_fsm_state = "ESCALATED_HUMAN" if rem2.action == "escalated" else "OPEN_NDR"
            else:
                for turn_text in turns:
                    t0 = time.perf_counter()
                    res = await orch.handle_customer_message(
                        session,
                        conversation_id=conv_id,
                        text=turn_text,
                        api_key=api_key,
                        sync_writeback=True,
                        today_override=freeze_date,
                    )
                    latencies_ms.append(int((time.perf_counter() - t0) * 1000))
                    texts = [str(m.get("text") or "") for m in res.messages]
                    turn_replies.append(texts)
                    bot_replies.extend(texts)
                    final_status = res.status
                    final_fsm_state = res.fsm_state
            cost_val = (
                await session.execute(
                    select(func.coalesce(func.sum(LLMUsageLog.cost_inr), 0)).where(
                        LLMUsageLog.conversation_id == conv_id
                    )
                )
            ).scalar_one()
            cost_inr = float(cost_val or 0.0)
    finally:
        root_logger.removeHandler(log_handler)
        await tms_client.aclose()
        await engine.dispose()

    return score_row(
        row=row,
        dataset=dataset,
        freeze_date=freeze_date,
        final_status=final_status,
        final_fsm_state=final_fsm_state,
        bot_replies=bot_replies,
        turn_replies=turn_replies,
        writes=mock_tms.writes_for(awb),
        captured_prompts=captured_prompts,
        captured_logs=captured_logs,
        latencies_ms=latencies_ms,
        cost_inr=cost_inr,
    )


async def run_suite(args: argparse.Namespace) -> list[RowResult]:
    install_pii_log_filter()
    pilot_rows = load_pilot_rows(Path(args.pack_zip), Path(args.dataset) if args.dataset else None)
    if args.stratified:
        pilot_rows = _stratified_sample(pilot_rows, args.stratified)
    elif args.limit:
        pilot_rows = pilot_rows[: args.limit]
    adv_rows = [] if args.skip_adversarial else load_adversarial_rows(Path(args.adversarial))

    freeze = date.fromisoformat(args.freeze_date)
    sem = asyncio.Semaphore(max(1, args.concurrency))

    async def _guarded(r: dict[str, Any], ds: str) -> RowResult:
        async with sem:
            return await _run_single_row(
                r,
                dataset=ds,
                mode=args.mode,
                provider=args.provider,
                allow_fallback=not args.no_fallback,
                gemini_model=args.gemini_model,
                default_freeze_date=freeze,
            )

    tasks = [_guarded(r, "pilot") for r in pilot_rows] + [
        _guarded(r, "adversarial") for r in adv_rows
    ]
    return list(await asyncio.gather(*tasks))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Dellivery NDR Rescue Agent G1 Eval Harness")
    parser.add_argument("--mode", choices=("mock", "live"), default="mock")
    parser.add_argument("--provider", choices=("sarvam", "gemini"), default="sarvam")
    parser.add_argument("--pack-zip", default=str(DEFAULT_PACK_ZIP))
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--adversarial", default=str(DEFAULT_ADV_PATH))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--stratified", type=int, default=0)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--freeze-date", default="2026-12-28")
    parser.add_argument("--no-fallback", action="store_true")
    parser.add_argument("--gemini-model", default=None)
    parser.add_argument("--save-json", default=None)
    parser.add_argument("--skip-adversarial", action="store_true")
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()

    results = asyncio.run(run_suite(args))
    pilot = [r for r in results if r.dataset == "pilot"]
    adv = [r for r in results if r.dataset == "adversarial"]
    p_ok = sum(1 for r in pilot if r.passed)
    a_ok = sum(1 for r in adv if r.passed)
    pii = sum(1 for r in results if r.pii_leaked)

    print(
        f"EVAL COMPLETE ({args.mode}/{args.provider}): "
        f"pilot={p_ok}/{len(pilot)}, adversarial={a_ok}/{len(adv)}, pii_leaks={pii}"
    )
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    failures = [r.__dict__ for r in results if not r.passed]
    (TRACES_DIR / "latest_failures.jsonl").write_text(
        "\n".join(json.dumps(f, ensure_ascii=False) for f in failures), encoding="utf-8"
    )
    if args.save_json:
        Path(args.save_json).write_text(
            json.dumps([r.__dict__ for r in results], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if args.write_report:
        md = build_report_markdown(
            results=results, mode=args.mode, provider=args.provider, freeze_date=args.freeze_date
        )
        write_report(DEFAULT_REPORT_PATH, md)
        print(f"Wrote {DEFAULT_REPORT_PATH}")


if __name__ == "__main__":
    main()
