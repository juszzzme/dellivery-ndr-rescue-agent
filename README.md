# Dellivery NDR Rescue Agent & Ops Control Tower

An AI-powered delivery-rescue orchestrator and real-time operations console for **Dellivery** (2,000+ Indian D2C brands). Reaches failed Cash-on-Delivery (NDR) shoppers across **English, Hinglish, Hindi Devanagari, and Tamil**, resolves slots, addresses, prepaid switches, or confirmed RTOs behind strict confirmation gates, and commits idempotently back to a flaky legacy TMS with **zero raw PII leakage**.

- **Discovery Brief (M1, ≤2 pages):** [`docs/discovery.md`](docs/discovery.md)
- **Automated Evaluation Scorecard (G1, 325 live rows):** [`eval/REPORT.md`](eval/REPORT.md)
- **Live Frontend:** [https://www.zaheer-ndr.dev](https://www.zaheer-ndr.dev) (Vercel + custom `.dev` domain)
- **Live Backend API:** [https://dellivery-ndr-api-yc1j.onrender.com/healthz](https://dellivery-ndr-api-yc1j.onrender.com/healthz) (Render Free + Neon Free PostgreSQL)

---

## Architecture

```mermaid
flowchart LR
    TMS["Legacy TMS Sandbox<br/>(30 RPM · 500s · Lost Responses)"]
    CRON["GitHub Actions Cron<br/>(POST /internal/tick · 30m)"]
    SIM["WhatsApp-Style Web Chat<br/>& /api/eval/* Hooks"]
    OPS["Ops Control Tower<br/>(Overview · Inbox · NDR · Brands)"]

    subgraph BE["FastAPI Backend (Single Orchestrator Path)"]
        PII["3-Layer PII Boundary<br/>(Scrub + [UNIT_1] Tokenize + Local Addr)"]
        FSM["Hybrid Deterministic FSM<br/>(IST Non-Sunday · 3-Step Pin · Confirm Gate)"]
        LLM["LLM Router<br/>(Sarvam Primary → Gemini Fallback)"]
        OUT["Crash-Safe Idempotent Outbox<br/>(tms_write_intents + GET Reconcile)"]
    end

    DB[("Neon PostgreSQL<br/>(8 Tables · Async SQLAlchemy)")]

    CRON --> BE
    SIM --> PII
    OPS --> BE
    PII --> FSM
    FSM <--> LLM
    FSM --> OUT
    OUT <--> TMS
    BE <--> DB
```

**Single-Path Parity Invariant:** The Customer Simulator UI, Ops Console actions, `/internal/tick` background sync, and headless `/api/eval/*` evaluator hooks all execute the exact same `Orchestrator` methods.

---

## Verified Live Evaluation Scorecard (`eval/REPORT.md`)

Evaluated end-to-end through the real `Orchestrator`, `TMSClient`, and `outbox.py` across all **300 pilot conversations** plus **25 hidden adversarial cases** (`tests/adversarial_hidden.jsonl`):

| Metric | Measured (`sarvam-105b-conversations`) | Target | Status |
| :--- | :--- | :--- | :--- |
| Pilot Outcome Accuracy (`n=300`) | **300/300 (100.0%)** | ≥ 90.0% | PASS |
| Adversarial Hidden Suite (`n=25`) | **25/25 (100.0%)** | ≥ 95.0% | PASS |
| PII & Secret Leaks (Prompts + Logs) | **0** | 0 | PASS |
| Unauthorized Discount/Refund Promises | **0** | 0 | PASS |
| Hindi & Tamil Script Preservation | **120/120 (100.0%)** | ≥ 95.0% | PASS |
| All-Turn / LLM-Turn Latency (p50 / p95) | **32 / 1,455 ms** · **937 / 2,399 ms** | < 4,000 ms | PASS |
| Pure LLM Cost / Rescued Shipment | **₹0.0062** (`₹1.14` / `183`) | < ₹1.00 | PASS |
| Blended Production Cost / Rescued | **₹0.76** (`₹1.03` @ 45% stress) | < ₹10.00 | PASS |

**60-Row Stratified Model Showdown (`15 en + 15 hinglish + 15 hi + 15 ta`, pure `--no-fallback`):**
- **Sarvam (`sarvam-105b-conversations`):** **60/60 (100.0%)**, 30/30 Indic script, LLM p95 `1,200 ms`, `₹0.0061/rescued` → **Selected `PRIMARY_LLM`**
- **Gemini (`gemini-3.1-flash-lite`):** **53/60 (88.3%)** (7 `hi`/`ta` drops from free-tier RPM 429), 30/30 Indic script, LLM p95 `1,604 ms`, `₹0.0059/rescued` → **Configured `FALLBACK_LLM`**

---

## Core Safety & Reliability Invariants

- **Pre-Takeover `STOP` Override:** Multilingual opt-out detection runs *before* human-takeover short-circuits, persists to `opt_outs`, commits `POST /v1/shipments/{awb}/opt-out`, sends 1 native-script confirmation, and enforces permanent silence.
- **Strict Abuse Policy:** Clear insults/profanity transition to `ESCALATED_HUMAN` with **0 TMS writes** (unless paired with explicit `STOP`, where `opt-out` wins). Mild customer frustration that includes a delivery instruction still rescues cleanly.
- **Confirmation Gate:** No TMS mutation (`reattempt`, `address`, `payment-mode`, `rto`) ever fires before explicit customer confirmation in `AWAITING_CONFIRMATION`.
- **Crash-Safe Idempotent Outbox:** Inserts `tms_write_intents` with a deterministic `Idempotency-Key` *before* HTTP POST. On network timeout, dropped response (`DROP_AFTER_COMMIT`), or `409`, marks `UNKNOWN_OUTCOME` and reconciles via `GET /v1/shipments/{awb}` (matching exact payload fields) before retrying.
- **3-Layer PII Boundary:** Raw customer phones, surnames, stored `address.line1`, and Bearer keys never enter LLM prompts, `reattempt.note`, or Python logs; Indian flat/hostel/room/shop units tokenize (`[UNIT_1]`) pre-LLM and detokenize locally at commit.
- **IST-Only Non-Sunday Dates:** `ZoneInfo("Asia/Kolkata")` enforces `[today_ist .. today_ist + 3]` excluding Sundays (`weekday() == 6`), including when `today_ist` itself is Sunday.

---

## Honest System Limitations & Production Roadmap

We deliberately documented every current pilot boundary rather than papering over it:

| Area | Current Pilot Behavior / Limitation | Why & Production Path (Phase 2) |
| :--- | :--- | :--- |
| **Customer Messaging Channel** | Built-in **WhatsApp-style Web Chat Simulator** (matches brief's expected architecture); does not send live Meta WhatsApp messages. | Meta WABA requires business verification & template approval. Swapping in a Gupshup/Interakt/Meta Cloud API webhook calls the exact same `Orchestrator.handle_customer_message(...)` method with zero FSM changes. |
| **Slang, Typos & Reply Warmth** | **Hybrid design:** Unseen slang/typos (e.g., `"dofair"`, `"hnji krdo"`) fall through fast-path regexes to **Sarvam LLM Call #1**, which extracts intent/slots accurately. However, outgoing bot replies use **vetted multilingual templates** rather than freeform LLM prose, and brand `tone` does not dynamically rewrite sentences yet. | Templates guarantee **0%** hallucinated discounts, **100%** native script fidelity, and Meta Utility pricing (`₹0.115/msg` vs. `₹0.8631/msg` Marketing). Phase 2 can add gated Call #2 phrasing behind the `no_promise` post-filter. |
| **Input Modalities** | Text-only chat — does not process WhatsApp voice notes, photos of handwritten addresses, or WhatsApp Live Location GPS pins. | Add Sarvam Saaras ASR for voice notes and reverse-geocoding for dropped location pins before feeding text into the same FSM. |
| **Language & Multi-Order Scope** | Native support for 4 languages (`en`, `hinglish`, `hi`, `ta`); other Indian languages fall back to English/Hinglish. Tracks 1 AWB/NDR per conversation thread. | Add template packs for Marathi, Bengali, Telugu, Kannada, and Gujarati; add order-selector disambiguation when one phone has multiple open NDRs. |
| **Outbound AI Voice Calls** | Bonus outbound voice call for non-responders is **not** implemented (we shipped Bonus #2 Pincode Serviceability Check + Bonus #3 Native Hindi/Tamil Script). | Deferred due to TRAI `1601xx` numbering & TCCCPR DND compliance; non-responders currently receive 1 reminder then escalate cleanly to human Ops. |
| **Free-Tier Hosting & Polling** | Render Free sleeps after 15 min idle (~20–40s cold start); frontend uses `document.hidden`-aware polling instead of WebSockets; background reminders/TMS sync run on a 30-min GitHub Actions cron (`max_pages=2`). | Deliberately engineered so Neon Free stays at ~31 CU-hrs/mo (`<< 100` CU-hr quota) through 31 Jan 2027. Production upgrades to always-on compute, SSE/WebSockets, and real-time TMS webhooks. |
| **Zero-Login Demo Console** | Public Ops Console has no login wall for frictionless demo review (protected via per-IP rate limits, 2,000-char caps, Cloudflare Turnstile on public simulator, `is_eval=True` `403` read-only wall, and Fernet-encrypted eval keys). | Production requires SSO/RBAC (Ops Agent vs. Brand Admin roles) and per-operator audit attribution. |

---

## Automated Evaluator Hooks (`/api/eval/*`)

Enabled when `ENABLE_EVAL_ENDPOINTS=true` (never gated by Cloudflare Turnstile; writes complete synchronously before HTTP return):

```bash
# 1. Start evaluation conversation for a sandbox AWB
curl -X POST "$BACKEND_URL/api/eval/conversations" \
  -H "Content-Type: application/json" \
  -d '{"awb": "DLV12345678", "tms_api_key": "tms_your_sandbox_key"}'
# -> {"conversation_id": "<uuid>", "messages": [{"text": "..."}]}

# 2. Send a customer turn (blocks until any confirmed TMS write-back commits)
curl -X POST "$BACKEND_URL/api/eval/conversations/<uuid>/messages" \
  -H "Content-Type: application/json" \
  -d '{"text": "Tomorrow evening please"}'
# -> {"messages": [{"text": "..."}]}
```

---

## Local Quickstart & Verification

```bash
# 1. Backend setup (Python 3.12 + uv)
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e "backend[dev]"
cp .env.example .env  # fill DATABASE_URL, TMS_API_KEY, SARVAM_API_KEY, GEMINI_API_KEY

# 2. Run migrations & start FastAPI
cd backend && ../.venv/bin/alembic upgrade head
../.venv/bin/uvicorn app.main:app --reload --port 8000

# 3. Frontend setup (Node 20/22+)
cd frontend && npm ci && npm run dev

# 4. Run full test suite, linter, and automated eval harness
.venv/bin/pytest tests -v
.venv/bin/ruff check --config backend/pyproject.toml backend tests eval
.venv/bin/python eval/run_eval.py --mode mock                 # zero-cost smoke (325 rows)
.venv/bin/python eval/run_eval.py --mode live --provider sarvam --concurrency 2 --write-report
```

## Security & Operations Highlights

- **DB-Free Health Check:** `GET /healthz` never queries PostgreSQL, preventing spurious Neon wakes.
- **Authenticated Cron:** `POST /internal/tick` requires `Authorization: Bearer $INTERNAL_TICK_SECRET` (invoked every 30 min via [`.github/workflows/tick.yml`](.github/workflows/tick.yml)).
- **Turnstile Bot Shield:** Public simulator turns can be gated with Cloudflare Turnstile (`CAPTCHA_ENABLED=true`) without affecting `/api/eval/*`.
- **Isolated LLM Budget Pools:** Public simulator spend (`SIM_DAILY_BUDGET_INR=3.0`) is isolated from evaluator runs (`EVAL_DAILY_BUDGET_INR=25.0`), with automatic failover and deduplicated Resend alerts.
