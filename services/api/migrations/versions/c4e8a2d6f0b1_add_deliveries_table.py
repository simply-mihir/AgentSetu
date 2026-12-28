"""add_deliveries_table

Revision ID: c4e8a2d6f0b1
Revises: b7d2e4f8a1c3
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4e8a2d6f0b1"
down_revision: str | None = "b7d2e4f8a1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("deliveries"):
        return  # already created by create_all in demo or sandbox mode
    op.create_table(
        "deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_id", sa.String(), nullable=False),
        sa.Column("buyer_id", sa.String(), nullable=False),
        *(sa.Column(name, sa.String(), nullable=False) for name in (
            "recipient_name", "phone", "line1", "line2", "city", "state", "postal_code",
            "status", "carrier", "tracking_number", "tracking_url",
        )),
        sa.Column("shipped_at", sa.DateTime(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.user_id"]),
    )
    op.create_index("ix_deliveries_transaction_id", "deliveries", ["transaction_id"], unique=True)
    for column in ("buyer_id", "status"):
        op.create_index(f"ix_deliveries_{column}", "deliveries", [column])


def downgrade() -> None:
    op.drop_table("deliveries")
