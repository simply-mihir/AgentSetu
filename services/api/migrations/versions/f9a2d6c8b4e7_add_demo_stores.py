"""add_demo_stores

Revision ID: f9a2d6c8b4e7
Revises: e8c4b1f6a9d3
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f9a2d6c8b4e7"
down_revision: str | None = "e8c4b1f6a9d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The table may exist already, created by create_all in demo or sandbox mode.
    if not sa.inspect(op.get_bind()).has_table("demo_stores"):
        op.create_table(
            "demo_stores",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False, unique=True),
            sa.Column("owner_id", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.ForeignKeyConstraint(["owner_id"], ["users.user_id"]),
        )
        op.create_index("ix_demo_stores_owner_id", "demo_stores", ["owner_id"])


def downgrade() -> None:
    op.drop_table("demo_stores")
