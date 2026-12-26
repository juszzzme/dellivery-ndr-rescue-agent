"""Add Fernet encrypted_eval_key and eval_key_expires_at columns to conversations.

Revision ID: 0002_add_eval_key_columns
Revises: 0001_initial_schema
Create Date: 2026-12-26 13:50:00+05:30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_eval_key_columns"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("encrypted_eval_key", sa.Text(), nullable=True))
    op.add_column(
        "conversations",
        sa.Column("eval_key_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "idx_conv_eval_key_expires",
        "conversations",
        ["eval_key_expires_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_conv_eval_key_expires", table_name="conversations")
    op.drop_column("conversations", "eval_key_expires_at")
    op.drop_column("conversations", "encrypted_eval_key")
