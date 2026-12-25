"""Initial schema for all 8 tables in PRD §4 + default brand_configs seed row.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-25 16:30:00+05:30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONBType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
BigIntPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UUIDType = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    # 1. brand_configs
    op.create_table(
        "brand_configs",
        sa.Column("brand_name", sa.Text(), nullable=False),
        sa.Column("tone", sa.Text(), nullable=False, server_default="warm_professional"),
        sa.Column(
            "allowed_actions",
            JSONBType,
            nullable=False,
            server_default='["reattempt","address","prepaid","rto"]',
        ),
        sa.Column(
            "supported_languages",
            JSONBType,
            nullable=False,
            server_default='["en","hinglish","hi","ta"]',
        ),
        sa.Column("max_reminders", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "escalation_phone",
            sa.Text(),
            nullable=False,
            server_default="+91-1800-120-3355",
        ),
        sa.Column(
            "allow_voice_fallback",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("max_reminders BETWEEN 0 AND 2", name="ck_brand_configs_max_reminders"),
        sa.PrimaryKeyConstraint("brand_name"),
    )

    # 2. conversations
    op.create_table(
        "conversations",
        sa.Column("id", UUIDType, nullable=False),
        sa.Column("tenant_hash", sa.Text(), nullable=False),
        sa.Column("awb", sa.Text(), nullable=False),
        sa.Column("ndr_id", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=False, server_default="default"),
        sa.Column("reason_code", sa.Text(), nullable=False),
        sa.Column("payment_mode", sa.Text(), nullable=False, server_default="COD"),
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("customer_first_name", sa.Text(), nullable=False, server_default="Customer"),
        sa.Column("phone_hash", sa.Text(), nullable=False),
        sa.Column("phone_masked", sa.Text(), nullable=False),
        sa.Column("preferred_language", sa.Text(), nullable=True),
        sa.Column("active_language", sa.Text(), nullable=False, server_default="en"),
        sa.Column("fsm_state", sa.Text(), nullable=False, server_default="OPEN_NDR"),
        sa.Column("owner", sa.Text(), nullable=False, server_default="bot"),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("outcome_action", sa.Text(), nullable=True),
        sa.Column("pending_action", JSONBType, nullable=False, server_default="{}"),
        sa.Column("address_meta", JSONBType, nullable=False, server_default="{}"),
        sa.Column("reminder_sent_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("landmark_reprompts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_eval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("ndr_attempted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_customer_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_bot_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("owner IN ('bot', 'human')", name="ck_conversations_owner"),
        sa.CheckConstraint(
            "status IN ('open', 'resolved', 'escalated', 'opted_out', 'rto_confirmed')",
            name="ck_conversations_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_hash", "ndr_id", name="uq_conversations_tenant_ndr"),
        sa.UniqueConstraint("tenant_hash", "awb", "ndr_id", name="uq_conversations_tenant_awb_ndr"),
    )
    op.create_index(
        "idx_conv_queue",
        "conversations",
        ["tenant_hash", "is_eval", "status", sa.desc("updated_at")],
    )
    op.create_index("idx_conv_awb", "conversations", ["tenant_hash", "awb"])

    # 3. messages
    op.create_table(
        "messages",
        sa.Column("id", BigIntPK, autoincrement=True, nullable=False),
        sa.Column("conversation_id", UUIDType, nullable=False),
        sa.Column("sender", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("detected_language", sa.Text(), nullable=True),
        sa.Column("metadata", JSONBType, nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "sender IN ('customer', 'bot', 'human_agent', 'system')",
            name="ck_messages_sender",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_msg_conv_id", "messages", ["conversation_id", "id"])

    # 4. shipment_events
    op.create_table(
        "shipment_events",
        sa.Column("id", BigIntPK, autoincrement=True, nullable=False),
        sa.Column("tenant_hash", sa.Text(), nullable=False),
        sa.Column("awb", sa.Text(), nullable=False),
        sa.Column("conversation_id", UUIDType, nullable=True),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("details", JSONBType, nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_events_awb", "shipment_events", ["tenant_hash", "awb", "id"])

    # 5. tms_write_intents
    op.create_table(
        "tms_write_intents",
        sa.Column("id", UUIDType, nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("tenant_hash", sa.Text(), nullable=False),
        sa.Column("awb", sa.Text(), nullable=False),
        sa.Column("conversation_id", UUIDType, nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("payload", JSONBType, nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("tms_response", JSONBType, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "action IN ('reattempt', 'address', 'payment-mode', 'rto', 'opt-out')",
            name="ck_tms_write_intents_action",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'UNKNOWN_OUTCOME', 'COMMITTED', 'FAILED_PERMANENT')",
            name="ck_tms_write_intents_status",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("idx_outbox_pending", "tms_write_intents", ["status", "updated_at"])

    # 6. opt_outs
    op.create_table(
        "opt_outs",
        sa.Column("id", BigIntPK, autoincrement=True, nullable=False),
        sa.Column("tenant_hash", sa.Text(), nullable=False),
        sa.Column("awb", sa.Text(), nullable=False),
        sa.Column("phone_hash", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default="customer_stop"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_hash", "awb", name="uq_opt_outs_tenant_awb"),
        sa.UniqueConstraint("tenant_hash", "phone_hash", name="uq_opt_outs_tenant_phone"),
    )

    # 7. scheduled_jobs
    op.create_table(
        "scheduled_jobs",
        sa.Column("id", BigIntPK, autoincrement=True, nullable=False),
        sa.Column("job_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=False),
        sa.Column("run_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "job_type IN ('send_reminder', 'retry_outbox')",
            name="ck_scheduled_jobs_job_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'cancelled')",
            name="ck_scheduled_jobs_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_type", "target_id", name="uq_scheduled_jobs_type_target"),
    )
    op.create_index("idx_jobs_due", "scheduled_jobs", ["status", "run_after"])

    # 8. llm_usage_logs
    op.create_table(
        "llm_usage_logs",
        sa.Column("id", BigIntPK, autoincrement=True, nullable=False),
        sa.Column("conversation_id", UUIDType, nullable=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cached_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cost_inr", sa.Numeric(10, 6), nullable=False, server_default=sa.text("0")),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_eval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_llm_usage_eval", "llm_usage_logs", ["is_eval", sa.desc("created_at")])

    # Seed mandatory "default" brand_configs row (idempotent)
    op.execute(
        sa.text(
            """
            INSERT INTO brand_configs (
                brand_name,
                tone,
                allowed_actions,
                supported_languages,
                max_reminders,
                escalation_phone,
                allow_voice_fallback
            ) VALUES (
                'default',
                'warm_professional',
                '["reattempt","address","prepaid","rto"]',
                '["en","hinglish","hi","ta"]',
                1,
                '+91-1800-120-3355',
                false
            )
            ON CONFLICT (brand_name) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.drop_index("idx_llm_usage_eval", table_name="llm_usage_logs")
    op.drop_table("llm_usage_logs")

    op.drop_index("idx_jobs_due", table_name="scheduled_jobs")
    op.drop_table("scheduled_jobs")

    op.drop_table("opt_outs")

    op.drop_index("idx_outbox_pending", table_name="tms_write_intents")
    op.drop_table("tms_write_intents")

    op.drop_index("idx_events_awb", table_name="shipment_events")
    op.drop_table("shipment_events")

    op.drop_index("idx_msg_conv_id", table_name="messages")
    op.drop_table("messages")

    op.drop_index("idx_conv_awb", table_name="conversations")
    op.drop_index("idx_conv_queue", table_name="conversations")
    op.drop_table("conversations")

    op.drop_table("brand_configs")
