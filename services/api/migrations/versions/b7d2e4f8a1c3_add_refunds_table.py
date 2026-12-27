"""add_refunds_table

Revision ID: b7d2e4f8a1c3
Revises: a3f1b7c92d4e
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d2e4f8a1c3"
down_revision: str | None = "a3f1b7c92d4e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("refunds"):
        return  # already created by create_all in demo or sandbox mode
    op.create_table(
        "refunds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("refund_id", sa.String(), nullable=False),
        sa.Column("transaction_id", sa.String(), nullable=False),
        sa.Column("merchant_id", sa.String(), nullable=False),
        sa.Column("buyer_id", sa.String(), nullable=False),
        sa.Column("amount_inr", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("provider_refund_id", sa.String(), nullable=True),
        sa.Column("decided_by", sa.String(), nullable=True),
        sa.Column("decision_note", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.user_id"]),
    )
    op.create_index("ix_refunds_refund_id", "refunds", ["refund_id"], unique=True)
    op.create_index("ix_refunds_transaction_id", "refunds", ["transaction_id"], unique=True)
    for column in ("merchant_id", "buyer_id", "status", "provider_refund_id"):
        op.create_index(f"ix_refunds_{column}", "refunds", [column])


def downgrade() -> None:
    op.drop_table("refunds")
