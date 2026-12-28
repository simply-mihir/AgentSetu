"""add_product_options

Revision ID: a8c3e6b1d4f9
Revises: f7b2d5a9c3e8
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a8c3e6b1d4f9"
down_revision: str | None = "f7b2d5a9c3e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("product_options"):
        return  # already created by create_all in demo or sandbox mode
    op.create_table(
        "product_options",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("merchant_id", sa.String(), nullable=False),
        sa.Column("product_id", sa.String(), nullable=False),
        sa.Column("group_id", sa.String(), nullable=False),
        sa.Column("options_json", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
        sa.UniqueConstraint("merchant_id", "product_id", name="uq_product_option"),
    )
    op.create_index("ix_product_options_merchant_id", "product_options", ["merchant_id"])
    op.create_index("ix_product_options_group_id", "product_options", ["group_id"])


def downgrade() -> None:
    op.drop_table("product_options")
