"""add_agent_keys

Revision ID: f7b2d5a9c3e8
Revises: e6a1c4f8b2d7
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f7b2d5a9c3e8"
down_revision: str | None = "e6a1c4f8b2d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # create_all may have made them already, in demo or sandbox mode
    existing = sa.inspect(op.get_bind()).get_table_names()
    if "agent_keys" not in existing:
        op.create_table(
            "agent_keys",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key_id", sa.String(), nullable=False),
            sa.Column("user_id", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("key_hash", sa.String(), nullable=False),
            sa.Column("last_four", sa.String(), nullable=False),
            sa.Column("max_order_inr", sa.Integer(), nullable=False),
            sa.Column("daily_limit_inr", sa.Integer(), nullable=False),
            sa.Column("can_approve", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.user_id"]),
        )
        op.create_index("ix_agent_keys_key_id", "agent_keys", ["key_id"], unique=True)
        op.create_index("ix_agent_keys_key_hash", "agent_keys", ["key_hash"], unique=True)
        op.create_index("ix_agent_keys_user_id", "agent_keys", ["user_id"])
    if "agent_orders" not in existing:
        op.create_table(
            "agent_orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("transaction_id", sa.String(), nullable=False),
            sa.Column("key_id", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
            sa.ForeignKeyConstraint(["key_id"], ["agent_keys.key_id"]),
        )
        op.create_index("ix_agent_orders_transaction_id", "agent_orders", ["transaction_id"], unique=True)
        op.create_index("ix_agent_orders_key_id", "agent_orders", ["key_id"])


def downgrade() -> None:
    op.drop_table("agent_orders")
    op.drop_table("agent_keys")
