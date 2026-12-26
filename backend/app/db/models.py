"""SQLAlchemy 2.0 ORM models for all 8 tables defined in PRD §4.

Designed for dual portability:
- Neon PostgreSQL gets native JSONB, BIGSERIAL, UUID, and TIMESTAMPTZ.
- In-memory SQLite (`aiosqlite`) tests get JSON, INTEGER PK autoincrement, and CHAR(32) UUIDs.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    desc,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Dual-dialect column types (Postgres native + SQLite test portability)
JSONBType = JSON().with_variant(JSONB(), "postgresql")
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")
UUIDType = Uuid(as_uuid=True)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all Dellivery NDR Agent ORM models."""


class BrandConfig(Base):
    """1. Per-brand policy configuration with mandatory 'default' fallback row (G2)."""

    __tablename__ = "brand_configs"
    __table_args__ = (
        CheckConstraint("max_reminders BETWEEN 0 AND 2", name="ck_brand_configs_max_reminders"),
    )

    brand_name: Mapped[str] = mapped_column(Text, primary_key=True)
    tone: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="warm_professional",
        server_default="warm_professional",
    )
    allowed_actions: Mapped[list[str]] = mapped_column(
        JSONBType,
        nullable=False,
        default=lambda: ["reattempt", "address", "prepaid", "rto"],
        server_default='["reattempt","address","prepaid","rto"]',
    )
    supported_languages: Mapped[list[str]] = mapped_column(
        JSONBType,
        nullable=False,
        default=lambda: ["en", "hinglish", "hi", "ta"],
        server_default='["en","hinglish","hi","ta"]',
    )
    max_reminders: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    escalation_phone: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="+91-1800-120-3355",
        server_default="+91-1800-120-3355",
    )
    allow_voice_fallback: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class Conversation(Base):
    """2. Active or completed NDR rescue conversation (1 thread per tenant + awb + ndr_id)."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("owner IN ('bot', 'human')", name="ck_conversations_owner"),
        CheckConstraint(
            "status IN ('open', 'resolved', 'escalated', 'opted_out', 'rto_confirmed')",
            name="ck_conversations_status",
        ),
        UniqueConstraint("tenant_hash", "ndr_id", name="uq_conversations_tenant_ndr"),
        UniqueConstraint("tenant_hash", "awb", "ndr_id", name="uq_conversations_tenant_awb_ndr"),
        Index("idx_conv_queue", "tenant_hash", "is_eval", "status", desc("updated_at")),
        Index("idx_conv_awb", "tenant_hash", "awb"),
        Index("idx_conv_eval_key_expires", "eval_key_expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    tenant_hash: Mapped[str] = mapped_column(Text, nullable=False)
    awb: Mapped[str] = mapped_column(Text, nullable=False)
    ndr_id: Mapped[str] = mapped_column(Text, nullable=False)
    brand: Mapped[str] = mapped_column(
        Text, nullable=False, default="default", server_default="default"
    )
    reason_code: Mapped[str] = mapped_column(Text, nullable=False)
    payment_mode: Mapped[str] = mapped_column(
        Text, nullable=False, default="COD", server_default="COD"
    )
    attempt_no: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    customer_first_name: Mapped[str] = mapped_column(
        Text, nullable=False, default="Customer", server_default="Customer"
    )
    phone_hash: Mapped[str] = mapped_column(Text, nullable=False)
    phone_masked: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_language: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_language: Mapped[str] = mapped_column(
        Text, nullable=False, default="en", server_default="en"
    )
    fsm_state: Mapped[str] = mapped_column(
        Text, nullable=False, default="OPEN_NDR", server_default="OPEN_NDR"
    )
    owner: Mapped[str] = mapped_column(Text, nullable=False, default="bot", server_default="bot")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="open", server_default="open")
    outcome_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending_action: Mapped[dict[str, Any]] = mapped_column(
        JSONBType, nullable=False, default=dict, server_default="{}"
    )
    address_meta: Mapped[dict[str, Any]] = mapped_column(
        JSONBType, nullable=False, default=dict, server_default="{}"
    )
    reminder_sent_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    landmark_reprompts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    is_eval: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    encrypted_eval_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    eval_key_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    ndr_attempted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_customer_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_bot_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class Message(Base):
    """3. Append-only conversation transcript."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "sender IN ('customer', 'bot', 'human_agent', 'system')",
            name="ck_messages_sender",
        ),
        Index("idx_msg_conv_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender: Mapped[str] = mapped_column(Text, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    detected_language: Mapped[str | None] = mapped_column(Text, nullable=True)
    msg_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONBType,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )


class ShipmentEvent(Base):
    """4. Chronological per-AWB append-only audit timeline (M4; zero raw PII)."""

    __tablename__ = "shipment_events"
    __table_args__ = (Index("idx_events_awb", "tenant_hash", "awb", "id"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    tenant_hash: Mapped[str] = mapped_column(Text, nullable=False)
    awb: Mapped[str] = mapped_column(Text, nullable=False)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    actor: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONBType, nullable=False, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )


class TMSWriteIntent(Base):
    """5. Crash-safe idempotent TMS write outbox (M2 & M4)."""

    __tablename__ = "tms_write_intents"
    __table_args__ = (
        CheckConstraint(
            "action IN ('reattempt', 'address', 'payment-mode', 'rto', 'opt-out')",
            name="ck_tms_write_intents_action",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'UNKNOWN_OUTCOME', 'COMMITTED', 'FAILED_PERMANENT')",
            name="ck_tms_write_intents_status",
        ),
        Index("idx_outbox_pending", "status", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    tenant_hash: Mapped[str] = mapped_column(Text, nullable=False)
    awb: Mapped[str] = mapped_column(Text, nullable=False)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="PENDING", server_default="PENDING"
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    tms_response: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class OptOut(Base):
    """6. Persistent opt-outs surviving restarts, blocking reminders & future turns (M6)."""

    __tablename__ = "opt_outs"
    __table_args__ = (
        UniqueConstraint("tenant_hash", "awb", name="uq_opt_outs_tenant_awb"),
        UniqueConstraint("tenant_hash", "phone_hash", name="uq_opt_outs_tenant_phone"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    tenant_hash: Mapped[str] = mapped_column(Text, nullable=False)
    awb: Mapped[str] = mapped_column(Text, nullable=False)
    phone_hash: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(
        Text, nullable=False, default="customer_stop", server_default="customer_stop"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )


class ScheduledJob(Base):
    """7. Scheduled jobs (reminders & outbox retries) executed by POST /internal/tick."""

    __tablename__ = "scheduled_jobs"
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('send_reminder', 'retry_outbox')",
            name="ck_scheduled_jobs_job_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'done', 'cancelled')",
            name="ck_scheduled_jobs_status",
        ),
        UniqueConstraint("job_type", "target_id", name="uq_scheduled_jobs_type_target"),
        Index("idx_jobs_due", "status", "run_after"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[str] = mapped_column(Text, nullable=False)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )


class LLMUsageLog(Base):
    """8. LLM token usage and cost ledger for G1 evals & Ops Console KPIs."""

    __tablename__ = "llm_usage_logs"
    __table_args__ = (Index("idx_llm_usage_eval", "is_eval", desc("created_at")),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    cached_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    completion_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    cost_inr: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), nullable=False, default=Decimal("0"), server_default=text("0")
    )
    latency_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    is_eval: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
