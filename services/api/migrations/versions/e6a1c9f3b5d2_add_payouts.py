"""add_payouts

Revision ID: e6a1c9f3b5d2
Revises: d2f7b4c8e6a3
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e6a1c9f3b5d2"
down_revision: str | None = "d2f7b4c8e6a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables may exist already, created by create_all in demo or sandbox mode.
    tables = sa.inspect(op.get_bind())
    if not tables.has_table("payout_accounts"):
        op.create_table(
            "payout_accounts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("holder_name", sa.String(), nullable=False),
            sa.Column("ifsc", sa.String(), nullable=False),
            sa.Column("account_encrypted", sa.String(), nullable=False),
            sa.Column("last4", sa.String(), nullable=False),
            sa.Column("updated_by", sa.String(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("merchant_id"),
        )
    if not tables.has_table("payouts"):
        op.create_table(
            "payouts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("payout_id", sa.String(), nullable=False),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("amount_inr", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("destination", sa.String(), nullable=False),
            sa.Column("reference", sa.String(), nullable=False),
            sa.Column("created_by", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("settled_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("payout_id"),
        )
        op.create_index("ix_payouts_merchant_id", "payouts", ["merchant_id"])
        op.create_index("uq_payout_pending", "payouts", ["merchant_id"], unique=True,
                        sqlite_where=sa.text("status = 'PENDING'"), postgresql_where=sa.text("status = 'PENDING'"))


def downgrade() -> None:
    op.drop_table("payouts")
    op.drop_table("payout_accounts")
