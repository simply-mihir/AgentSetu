"""add_charges

Revision ID: c9e5a3d1f7b8
Revises: b4d8f2a7c6e1
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9e5a3d1f7b8"
down_revision: str | None = "b4d8f2a7c6e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables may exist already, created by create_all in demo or sandbox mode.
    tables = sa.inspect(op.get_bind())
    if not tables.has_table("store_charges"):
        op.create_table(
            "store_charges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("delivery_fee_inr", sa.Integer(), nullable=False),
            sa.Column("free_delivery_from_inr", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("merchant_id"),
        )
    if not tables.has_table("discount_codes"):
        op.create_table(
            "discount_codes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("code", sa.String(), nullable=False),
            sa.Column("percent", sa.Integer(), nullable=True),
            sa.Column("amount_inr", sa.Integer(), nullable=True),
            sa.Column("max_discount_inr", sa.Integer(), nullable=True),
            sa.Column("min_order_inr", sa.Integer(), nullable=False),
            sa.Column("max_uses", sa.Integer(), nullable=True),
            sa.Column("once_per_buyer", sa.Boolean(), nullable=False),
            sa.Column("last_day", sa.Date(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("merchant_id", "code", name="uq_discount_code"),
        )
        op.create_index("ix_discount_codes_merchant_id", "discount_codes", ["merchant_id"])
    if not tables.has_table("order_charges"):
        op.create_table(
            "order_charges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("transaction_id", sa.String(), nullable=False),
            sa.Column("items_inr", sa.Integer(), nullable=False),
            sa.Column("delivery_inr", sa.Integer(), nullable=False),
            sa.Column("discount_inr", sa.Integer(), nullable=False),
            sa.Column("discount_code", sa.String(), nullable=True),
            sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
            sa.UniqueConstraint("transaction_id"),
        )


def downgrade() -> None:
    op.drop_table("order_charges")
    op.drop_table("discount_codes")
    op.drop_table("store_charges")
