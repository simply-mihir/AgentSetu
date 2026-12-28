"""add_order_fees

Revision ID: d3a7f5c2e8b1
Revises: c1e9b7f4d2a6
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d3a7f5c2e8b1"
down_revision: str | None = "c1e9b7f4d2a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The table may exist already, created by create_all in demo or sandbox mode.
    if not sa.inspect(op.get_bind()).has_table("order_fees"):
        op.create_table(
            "order_fees",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("transaction_id", sa.String(), nullable=False, unique=True),
            sa.Column("rate_bp", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
        )


def downgrade() -> None:
    op.drop_table("order_fees")
