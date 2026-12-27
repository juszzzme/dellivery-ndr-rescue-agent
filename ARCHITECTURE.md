# System Architecture — Dellivery NDR Rescue Agent

This document describes the production architecture, state machine, crash-safe TMS write-back protocol, PII boundary, and deployment topology of the **Dellivery NDR Rescue Agent**.

---

## 1. End-to-End System Topology

```mermaid
flowchart LR
    USER["Customer / Evaluator<br/>(Web Simulator or /api/eval/*)"]
    OPS["Ops Agent<br/>(zaheer-ndr.dev · Vercel)"]
    CRON["GitHub Actions Cron<br/>(tick.yml · every 30 min)"]
    CF["Cloudflare Turnstile<br/>(Public Simulator Only)"]
    TMS["Dellivery Legacy TMS<br/>(30 RPM · 500s · Dropped Writes)"]

    subgraph RENDER["Render Free · FastAPI Backend (Single Orchestrator Path)"]
        SEC["Security Layer<br/>(Per-IP LRU Rate Limit · 2000-Char Cap · Scrubbed 500s)"]
        PII["3-Layer PII Boundary<br/>(Phone/Key Scrub · [UNIT_1] Tokenize · Local Addr)"]
        ORCH["Unified Orchestrator<br/>(Priority Pipeline: STOP → Human → Abuse → FSM)"]
        LLM["Multi-Provider LLM Router<br/>(Sarvam 105B Primary → Gemini 3.1 Flash-Lite Fallback)"]
        OUT["Crash-Safe TMS Outbox<br/>(tms_write_intents + Deterministic Idempotency-Key)"]
        RL["Per-Key TMS Token Bucket<br/>(26 RPM Interactive · 20 RPM Background)"]
    end

    DB[("Neon Free PostgreSQL<br/>(8 Tables · Async SQLAlchemy + Alembic)")]

    USER --> CF --> SEC
    OPS --> SEC
    CRON -->|"Bearer $INTERNAL_TICK_SECRET"| SEC
    SEC --> PII --> ORCH
    ORCH <--> LLM
    ORCH --> OUT --> RL <--> TMS
    ORCH <--> DB
    OUT <--> DB
```

**Single-Path Parity Invariant:** The Customer Simulator UI, Ops Console actions, `/internal/tick` cron, and headless `/api/eval/*` hooks all invoke the exact same `Orchestrator` methods (`start_conversation`, `handle_customer_message`, `send_reminder_or_escalate`). `/api/eval/*` runs with `sync_writeback=True` and `is_eval=True` (excluded from default live KPIs).

---

## 2. Hybrid Deterministic FSM & Priority Pipeline

Every incoming customer message passes through a strict priority pipeline before any LLM call or TMS write:

```mermaid
stateDiagram-v2
    [*] --> OPEN_NDR: NDR_INGESTED (Turn-0 sent)
    OPEN_NDR --> OPTED_OUT: Pre-Takeover STOP (immediate POST /opt-out)
    OPEN_NDR --> ESCALATED_HUMAN: Clear Abuse (0 TMS writes) or 2nd Timeout
    OPEN_NDR --> COLLECTING_SLOT: Partial date/slot or Sunday rejected
    OPEN_NDR --> COLLECTING_ADDRESS: ADDRESS_ISSUE / 5-digit or unserviceable pin
    OPEN_NDR --> CLARIFYING_REFUSAL: Uncertain ("maybe brother ordered")
    OPEN_NDR --> AWAITING_CONFIRMATION: Complete slot / address / prepaid / RTO

    COLLECTING_SLOT --> AWAITING_CONFIRMATION: Valid IST non-Sunday date + slot
    COLLECTING_ADDRESS --> AWAITING_CONFIRMATION: Deliverable line1 + 6-digit serviceable pin + landmark
    COLLECTING_ADDRESS --> ESCALATED_HUMAN: Repeated vague address (0 TMS writes)
    CLARIFYING_REFUSAL --> AWAITING_CONFIRMATION: Customer confirms slot or explicit RTO

    AWAITING_CONFIRMATION --> RESOLVED: Explicit Confirm -> Outbox Commit (reattempt/address/prepaid)
    AWAITING_CONFIRMATION --> RTO_CONFIRMED: Explicit Confirm -> Outbox Commit (rto)
    AWAITING_CONFIRMATION --> AWAITING_CONFIRMATION: Mid-confirm correction (re-echoes, 0 writes yet)
    AWAITING_CONFIRMATION --> ESCALATED_HUMAN: Unrecoverable TMS failure

    OPTED_OUT --> [*]: Permanent Silence
    ESCALATED_HUMAN --> [*]: Human Ops Takeover
```

---

## 3. Crash-Safe Idempotent TMS Outbox (`DROP_AFTER_COMMIT` Recovery)

The legacy TMS occasionally drops HTTP responses *after* committing a write. Blind retries double-book courier runs. Our outbox protocol prevents duplicate mutations:

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant DB as Neon Postgres (tms_write_intents)
    participant T as Legacy TMS API

    O->>DB: 1. Row-lock conversation (SELECT FOR UPDATE) & verify owner == 'bot'
    O->>DB: 2. INSERT tms_write_intents (PENDING, deterministic Idempotency-Key)
    O->>T: 3. POST /v1/shipments/{awb}/{action} + Idempotency-Key
    alt HTTP 200 OK
        T-->>O: 200 OK (committed)
        O->>DB: Mark COMMITTED + log TMS_WRITE_COMMITTED
    else Network Timeout / Connection Drop / HTTP 409
        T--xO: Dropped response (outcome unknown!)
        O->>DB: Mark UNKNOWN_OUTCOME
        O->>T: 4. GET /v1/shipments/{awb} (reconcile ground truth)
        alt Exact payload already reflected in TMS
            T-->>O: Mutation present!
            O->>DB: Mark COMMITTED (0 duplicate POSTs!)
        else Mutation absent in TMS
            T-->>O: Unchanged
            O->>T: 5. Safe bounded retry with SAME Idempotency-Key
        end
    end
```

---

## 4. Relational Data Model (8 PostgreSQL Tables)

```mermaid
erDiagram
    brand_configs ||--o{ conversations : "governs policy"
    conversations ||--o{ messages : "contains"
    conversations ||--o{ shipment_events : "logs timeline"
    conversations ||--o{ tms_write_intents : "guards writes"
    conversations ||--o{ llm_usage_logs : "tracks cost"
    opt_outs ||--o{ conversations : "blocks outreach"
```

| Table | Purpose | Key Safety / Concurrency Columns |
| :--- | :--- | :--- |
| `brand_configs` | Per-brand policy (`G2`) | `brand_name`, `tone`, `allowed_actions`, `languages`, `max_reminders`, `escalation_phone` |
| `conversations` | Core NDR thread & FSM state | `tenant_hash`, `awb`, `phone_hash`, `phone_masked`, `fsm_state`, `owner`, `version`, `is_eval`, `eval_tms_api_key_enc` |
| `messages` | Full chat transcript | `conversation_id`, `sender` (`bot`/`customer`/`human_agent`), `text` (PII-scrubbed), `detected_language` |
| `shipment_events` | Immutable per-AWB audit timeline | `conversation_id`, `event_type`, `actor`, `details` JSONB |
| `tms_write_intents` | Crash-safe Outbox ledger | `idempotency_key` (unique), `action`, `payload`, `status` (`PENDING`/`UNKNOWN_OUTCOME`/`COMMITTED`/`FAILED`), `attempts` |
| `opt_outs` | Permanent `STOP` registry | `(tenant_hash, phone_hash)` unique index, `reason` |
| `scheduled_jobs` | Cron cursors & reminder/alert state | `job_type`, `status`, `cursor` (e.g. `since_id`), `next_run_at` |
| `llm_usage_logs` | Token & INR spend telemetry | `provider`, `model`, `prompt_tokens`, `cached_tokens`, `completion_tokens`, `cost_inr`, `is_eval` |

---

## 5. Key Architectural Trade-Offs

| Decision | Trade-Off Made | Why We Chose It |
| :--- | :--- | :--- |
| **Hybrid FSM + Bounded LLM** over pure LLM tool-calling | Less freeform prose; replies come from vetted templates | Guarantees **0%** unauthorized discount promises, **100%** Hindi/Tamil script fidelity, deterministic IST non-Sunday dates, and Meta Utility pricing (`₹0.115/msg` vs `₹0.8631/msg` Marketing). |
| **Sarvam Primary + Gemini Fallback** over single-provider LLM | Extra router + failover logic | Sarvam scored **60/60 (100%)** vs Gemini **53/60 (88.3%)** on our 60-row multilingual showdown; Gemini (`gemini-3.1-flash-lite`) provides automatic zero-downtime failover on HTTP 402/5xx. |
| **Transactional Outbox (`tms_write_intents`)** over direct HTTP retry | Extra DB write before every TMS mutation | Prevents double-booked courier runs when legacy TMS drops responses after committing (`DROP_AFTER_COMMIT` verified). |
| **30-Min Cron (`/internal/tick`) + Polling** over 24/7 worker / WebSockets | Up to 30 min cron lag; 2.5s active-tab poll | Keeps Neon Free at **~31 CU-hrs/mo** (`<< 100` CU-hr quota) with DB-free `/healthz` and `document.hidden` pause so the live demo stays up through **31 Jan 2027** at ₹0. |
| **Zero-Login Demo Console** over full RBAC auth | Public read-only Ops visibility | Eliminates friction for evaluators while protecting writes via per-IP rate limits, 2,000-char caps, Cloudflare Turnstile on public simulator turns, `is_eval=True` `403` walls, and Fernet-encrypted eval keys. |

---

## 6. 3-Layer PII Boundary & Security Controls

1. **Zero Raw PII to Third-Party LLMs:** Raw customer phone numbers, surnames, stored `address.line1`, and Bearer tokens are stripped before LLM Call #1 (`app/safety/pii.py`).
2. **Reversible Indian Premise Tokenization:** Flat/house/room/hostel/PG/shop/gate numbers are replaced with `[UNIT_1]`, `[UNIT_2]` pre-LLM and detokenized locally at confirmation echo and TMS commit. Clean addresses parse 100% locally (`0%` LLM PII, `₹0` cost).
3. **Global Log & Error Scrubbing:** `PIIScrubbingLogFilter` scrubs 10-digit Indian phones, Bearer tokens, and API keys from Python logs and `500` responses.
4. **Public-URL Hardening:** Per-IP LRU rate limiting (`sim=10`, `ops=20`, `eval=60` RPM), 2,000-char message cap, Fernet-encrypted eval keys (purged at terminal state or 2h TTL), `is_eval=True` `403` read-only wall on Ops write endpoints, isolated daily LLM budget pools (`SIM=₹3`, `EVAL=₹25`), and Cloudflare Turnstile on public simulator turns (never on `/api/eval/*`).

---

## 7. Free-Tier Hosting & Quota Engineering (SLA Through 31 Jan 2027)

- **Frontend:** React + Vite + TypeScript + Tailwind CSS on **Vercel Free** (`https://www.zaheer-ndr.dev`), with SPA rewrites (`frontend/vercel.json`) and `document.hidden`-aware polling.
- **Backend:** Python 3.12 + FastAPI + Async SQLAlchemy (`asyncpg`) + Alembic on **Render Free** (`render.yaml`), with a strictly **DB-free** `GET /healthz`.
- **Database:** **Neon Free PostgreSQL** (the 8 tables above).
- **30-Min Cron:** `.github/workflows/tick.yml` warms `/healthz` and triggers `POST /internal/tick` (`max_pages=2`) every 30 minutes (~31 CU-hrs/month << Neon's 100 CU-hr/month limit).
