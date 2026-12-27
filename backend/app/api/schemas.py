"""Strict Pydantic v2 request/response DTOs for all Phase 3 API routes.

Hard Invariants:
- All customer/agent chat inputs enforce `max_length=2000` (token-bomb defense at HTTP 422).
- `ConversationSummaryOut` and `ConversationDetailOut` NEVER include `encrypted_eval_key`,
  `eval_key_expires_at`, or `phone_hash` (`extra="ignore"` strips any ORM secret fields).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_CHAT_CHARS = 2000

AllowedActionLiteral = Literal["reattempt", "address", "prepaid", "rto"]
OverrideActionLiteral = Literal["reattempt", "address", "payment-mode", "rto"]
SupportedLanguageLiteral = Literal["en", "hinglish", "hi", "ta"]


# --- Health & Security / Captcha ---


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str = "1.0.0"
    captcha_enabled: bool


class VerifyCaptchaRequest(BaseModel):
    token: str = Field(default="", max_length=4096)


class VerifyCaptchaResponse(BaseModel):
    session_token: str
    expires_in_seconds: int
    max_turns: int
    captcha_enabled: bool


# --- /api/eval/* Parity Contracts (Exact Problem_Statement.txt JSON shape) ---


class EvalStartRequest(BaseModel):
    awb: str = Field(..., min_length=1, max_length=64)
    tms_api_key: str = Field(..., min_length=1, max_length=512)


class EvalMessageItem(BaseModel):
    text: str


class EvalStartResponse(BaseModel):
    conversation_id: str
    messages: list[EvalMessageItem]


class EvalMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHAT_CHARS)


class EvalMessageResponse(BaseModel):
    messages: list[EvalMessageItem]


# --- Brand Config (G2) ---


class BrandConfigUpdate(BaseModel):
    tone: str = Field(..., min_length=1, max_length=80)
    allowed_actions: list[AllowedActionLiteral] = Field(default_factory=list)
    supported_languages: list[SupportedLanguageLiteral] = Field(..., min_length=1)
    max_reminders: int = Field(..., ge=0, le=2)
    escalation_phone: str = Field(..., min_length=3, max_length=40)
    allow_voice_fallback: bool = False


class BrandConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    brand_name: str
    tone: str
    allowed_actions: list[str]
    supported_languages: list[str]
    max_reminders: int
    escalation_phone: str
    allow_voice_fallback: bool
    updated_at: datetime


# --- Ops Console Read Models ---


class ConversationSummaryOut(BaseModel):
    """Public Ops Console summary; explicitly excludes encrypted_eval_key & phone_hash."""

    model_config = ConfigDict(from_attributes=True, extra="ignore")

    id: uuid.UUID
    awb: str
    ndr_id: str
    brand: str
    reason_code: str
    payment_mode: str
    attempt_no: int
    customer_first_name: str
    phone_masked: str
    preferred_language: str | None = None
    active_language: str
    fsm_state: str
    owner: str
    status: str
    outcome_action: str | None = None
    reminder_sent_count: int
    is_eval: bool
    version: int
    ndr_attempted_at: datetime | None = None
    last_customer_at: datetime | None = None
    last_bot_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationSummaryOut]
    total: int
    limit: int
    offset: int


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore", populate_by_name=True)

    id: int
    conversation_id: uuid.UUID
    sender: str
    text: str
    detected_language: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="msg_metadata")
    created_at: datetime


class ShipmentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    id: int
    awb: str
    conversation_id: uuid.UUID | None = None
    event_type: str
    actor: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationDetailOut(BaseModel):
    conversation: ConversationSummaryOut
    pending_action: dict[str, Any] = Field(default_factory=dict)
    address_meta: dict[str, Any] = Field(default_factory=dict)
    messages: list[MessageOut]
    events: list[ShipmentEventOut]


class LLMCreditStatusOut(BaseModel):
    primary_provider: str
    fallback_provider: str | None = None
    active_provider: str
    primary_credit_exhausted: bool
    sim_budget_tripped: bool
    eval_budget_tripped: bool
    last_alert_reason: str | None = None
    last_alert_at_ist: str | None = None


class MetricsOut(BaseModel):
    total_ndrs: int
    contacted: int
    resolved: int
    rescued_count: int
    rescued_pct: float
    rto_count: int
    escalated_count: int
    opted_out_count: int
    open_count: int
    median_ttr_seconds: float | None = None
    mean_ttr_seconds: float | None = None
    est_llm_cost_inr: float
    est_blended_cost_per_rescued_inr: float
    include_eval: bool
    llm_credit_status: LLMCreditStatusOut


# --- Ops Console Write, Simulator & Cron Models ---


class AgentMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHAT_CHARS)


class SimulateCustomerRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHAT_CHARS)


class OverrideRequest(BaseModel):
    action: OverrideActionLiteral
    payload: dict[str, Any] = Field(default_factory=dict)


class CreateSandboxNDRRequest(BaseModel):
    awb: str | None = Field(default=None, max_length=64)
    reason_code: str = Field(default="CUSTOMER_UNAVAILABLE", max_length=64)
    brand: str = Field(default="default", max_length=80)
    payment_mode: Literal["COD", "PREPAID"] = "COD"
    customer_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    pincode: str | None = Field(default=None, max_length=12)
    preferred_language: str | None = Field(default=None, max_length=16)


class SyncNowResponse(BaseModel):
    polled: int
    started: int
    skipped: int


class TickSummaryOut(BaseModel):
    polled_ndrs: int
    ingested: int
    reminders_processed: int
    outbox_retried: int
    eval_keys_purged: int
    elapsed_ms: int = 0
    timed_out: bool = False
    job_timings_ms: dict[str, int] = Field(default_factory=dict)
