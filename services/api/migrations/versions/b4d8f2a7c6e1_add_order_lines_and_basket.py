"""add_order_lines_and_basket

Revision ID: b4d8f2a7c6e1
Revises: a8c3e6b1d4f9
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b4d8f2a7c6e1"
down_revision: str | None = "a8c3e6b1d4f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables may exist already, created by create_all in demo or sandbox mode.
    tables = sa.inspect(op.get_bind())
    if not tables.has_table("order_lines"):
        op.create_table(
            "order_lines",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("transaction_id", sa.String(), nullable=False),
            sa.Column("product_id", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("unit_price_inr", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
            sa.UniqueConstraint("transaction_id", "product_id", name="uq_order_line"),
        )
        op.create_index("ix_order_lines_transaction_id", "order_lines", ["transaction_id"])
    if not tables.has_table("basket_items"):
        op.create_table(
            "basket_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(), nullable=False),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("product_id", sa.String(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.user_id"]),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("user_id", "merchant_id", "product_id", name="uq_basket_item"),
        )
        op.create_index("ix_basket_items_user_id", "basket_items", ["user_id"])


def downgrade() -> None:
    op.drop_table("basket_items")
    op.drop_table("order_lines")
