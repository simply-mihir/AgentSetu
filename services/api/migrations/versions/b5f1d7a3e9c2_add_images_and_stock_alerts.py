"""add_images_and_stock_alerts

Revision ID: b5f1d7a3e9c2
Revises: a8d4e2b6c1f9
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5f1d7a3e9c2"
down_revision: str | None = "a8d4e2b6c1f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables may exist already, created by create_all in demo or sandbox mode.
    tables = sa.inspect(op.get_bind())
    if not tables.has_table("images"):
        op.create_table(
            "images",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("image_id", sa.String(), nullable=False),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("content_type", sa.String(), nullable=False),
            sa.Column("data", sa.LargeBinary(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
        )
        op.create_index("ix_images_image_id", "images", ["image_id"], unique=True)
        op.create_index("ix_images_merchant_id", "images", ["merchant_id"])
    if not tables.has_table("stock_alerts"):
        op.create_table(
            "stock_alerts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("low_stock_at", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
        )
        op.create_index("ix_stock_alerts_merchant_id", "stock_alerts", ["merchant_id"], unique=True)


def downgrade() -> None:
    op.drop_table("stock_alerts")
    op.drop_table("images")
