# Discovery Brief: Dellivery NDR Rescue Agent Pilot

**Prepared for:** Ritu Malhotra (Head of Last-Mile Operations, Dellivery)  
**Author:** Forward Deployed Engineer (5-Day Placement) | **Target Pilot:** 4-Week Gurugram COD Rescue Rollout

---

## 1. Users & Stakeholders

| Stakeholder | Daily Pain Today | What Success Looks Like |
| :--- | :--- | :--- |
| **Ritu Malhotra** (Head of Ops) | Churning high-COD brands over 31% RTO; ₹42–₹58 manual rescue cost; no unit-economics visibility | Pilot RTO **<24%**, blended rescue cost **<₹10**, transparent per-brand audit trail for Finance |
| **Fatima & 40-Person NDR Desk** | Calling spreadsheets reaches ~35% of NDRs, often *after* couriers mark RTO; abusive calls burn morale | Live queue with filters, 1-click **Human Takeover**, auto-handled routine slots/addresses, polite abuse escalation |
| **Karan (TMS Engineering)** | Legacy 30 RPM/key TMS returns random 500s and drops write responses; duplicate reschedules penalise riders | Strict `<30 RPM` pacing, deterministic `Idempotency-Key` outbox, pre-write pincode validation |
| **~2,000 D2C Brands** | ₹150–₹200 lost per RTO; unauthorized discount promises cause billing disputes | Configurable per-brand tone & allowed actions; **0%** unauthorized discount/refund promises |
| **Bharat COD Shoppers** | Missed calls; broken address forms; English-only bots they ignore | Fast, respectful chat within 30 min in **English, Hinglish, Hindi Devanagari, or Tamil** |

---

## 2. Today's Workflow vs. Target Automated Rescue

Today, failed COD deliveries sit in static spreadsheets until Gurugram agents call customers hours later—reaching only **~35%**, frequently after hub cut-offs trigger automatic RTO, at **₹42–₹58 per rescued shipment**.

In the target workflow, an automated orchestrator ingests NDR events from the TMS feed, contacts **>95% of customers within 30 minutes** in their preferred language, and resolves actionable failures across four structured flows: (1) **re-attempt date/slot** (`today..+3 IST`, excluding Sundays), (2) **corrected Indian address** (unit/hostel/landmark + live 6-digit pincode serviceability check), (3) **COD-to-prepaid switch** (surfacing TMS-verified payment links), or (4) **confirmed RTO** after clarifying family orders. Every TMS mutation waits behind an explicit **confirmation gate** (only `STOP` opt-out commits immediately), writes idempotently back to the TMS, and logs a full per-AWB timeline for Ops takeover at any moment. Measured blended cost is **₹0.76/rescued** (or **₹1.03/rescued** at a conservative 45% conversion stress test)—**~10× below the ₹10 ceiling**.

---

## 3. Cohort Reconciliation: 18% Network NDR vs. 31% Pilot RTO

The client brief cites **~18% first-attempt COD failure** alongside a **31% pilot RTO baseline** (target **<24%**). Within any single shipment cohort, delivery-failure RTO cannot exceed NDR (`RTO ≤ NDR`). Reconciling both figures upfront prevents reporting disputes with Finance and brands:

- **Cohort selection bias:** 18% is the network-wide COD NDR average across all 2,000 brands. The churning pilot cohort (high-COD apparel and beauty D2C brands) experiences **~45% first-attempt NDR → ~31% final RTO** after manual desk recovery (~31% of NDRs rescued).
- **Metric hygiene:** Some brands conflate delivery-failure RTO with post-delivery customer returns. Pilot dashboards will isolate *NDR-originated RTO* on the exact same brand cohort.
- **Monthly impact (10,000 COD orders/month on pilot cohort):** ~4,500 NDRs → manual desk rescues ~1,400 (31% RTO) vs. automated chat rescuing ~2,100 (24% RTO) = **+700 incremental rescues/month**, saving brands **₹1.05L–₹1.40L/month** in two-way freight at **~₹1.5k–₹2.2k/month** in blended chat + AI cost.

---

## 4. Measurable KPIs & Week-1 Rollout Guardrails

| KPI | Current Baseline | 4-Week Pilot Target | Measurement Source |
| :--- | :--- | :--- | :--- |
| Pilot Cohort RTO Rate | 31.0% | **< 24.0%** | TMS final shipment status (cohort-matched) |
| Customer Contact Rate | ~35% (manual calls) | **> 95% within 30 min** | `NDR_INGESTED` → Turn-0 timestamp |
| Re-attempt Delivery Success | Unverified | **> 70%** | TMS next-attempt delivered / scheduled |
| Median Time to Resolve | Several hours | **< 2 hours** (target `<30m`) | `created_at` → `resolved_at` in Ops Console |
| Blended Cost / Rescued | ₹42–₹58 | **< ₹10.00** (est. `₹0.76–₹1.03`) | LLM ledger + WhatsApp Utility (`₹0.115/msg`) |
| PII / Promise / Opt-Out Leaks | Ad-hoc | **0.0%** | Automated audit + 325-row eval suite |

**Week-1 Canary Rollout:** Start at **5% traffic across 2 pilot brands** (shadow-audited by Fatima's leads on Day 1–2) before scaling to 25% → 100%. **Hard Automatic Abort Triggers** (instant kill-switch to human-only mode): customer opt-out rate **>5%**, wrong or duplicate TMS write rate **>0.5%**, or **any single** PII leak or unauthorized discount/refund promise.

---

## 5. Pilot Scope vs. Explicit Non-Scope

- **In Scope (Shipped in Pilot):** Hybrid deterministic FSM + multilingual extraction (`en`, `hinglish`, `hi`, `ta`); WhatsApp-style web chat simulator + `/api/eval/*` parity hooks; crash-safe idempotent TMS outbox with `GET /v1/shipments/{awb}` reconciliation; live pincode serviceability gate; per-brand rules (`allowed_actions`, `max_reminders`, `escalation_phone`); 3-panel Ops Console with live metrics, per-AWB timeline, and human takeover; 300-row + 25-adversarial eval harness (`100%` pass, `0` leaks).
- **Explicitly Out of Scope (Phase 2 Production):**
  - **Live Meta WhatsApp Business API (WABA) provisioning:** Requires Meta Business Verification & template approval; our channel adapter plugs directly into the exact same `Orchestrator.handle_customer_message(...)` pipeline.
  - **Outbound PSTN AI voice calls for non-responders:** Deferred due to TRAI `1601xx` numbering/TCCCPR DND compliance and telephony latency; non-responders receive 1 reminder then escalate cleanly to Gurugram agents.
  - **Fake delivery-attempt detection & custom UPI gateway:** Detecting fake courier remarks requires rider GPS/IVR telemetry; payment links remain TMS-generated.

---

## 6. Top Production Risks & Mitigations

1. **Meta Oct 2026 Marketing-Rate Reclassification (7.5× Cost Spike):** Any promotional or discount phrasing reclassifies WhatsApp conversations from Utility (`₹0.115/msg`) to Marketing (`₹0.8631/msg`), threatening Ritu's ₹10 ceiling and brand contracts. *Mitigation:* Vetted utility reply templates plus a deterministic multilingual `no_promise` post-filter (`0/325` violations).
2. **DPDP Act (May 2027) & Legal PII Mandate:** Sending raw customer phones or stored addresses to third-party AI APIs violates Legal policy. *Mitigation:* 3-layer PII boundary—raw phones, surnames, and stored addresses never enter LLM prompts; unit numbers tokenize (`[UNIT_1]`) pre-LLM and detokenize locally at commit; global log redaction scrubs phones/tokens; clean addresses parse 100% locally (`0%` LLM PII).
3. **Flaky Legacy TMS (500s, 429s, Lost Responses):** Blind retries cause double-booked courier runs. *Mitigation:* Per-key 26 RPM token bucket + pre-flight `tms_write_intents` outbox + deterministic `Idempotency-Key` + `GET /v1/shipments/{awb}` payload-matched reconciliation before any retry (`DROP_AFTER_COMMIT` verified).
4. **Abuse, Opt-Out & Spam Compliance:** `STOP` detection runs *before* human-takeover short-circuits, writes `/opt-out`, and enforces permanent silence; clear abuse transitions to `ESCALATED_HUMAN` with **0 TMS writes**; non-responders cap strictly at 1 reminder.
