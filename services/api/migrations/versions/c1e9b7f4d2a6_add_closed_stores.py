"""add_closed_stores

Revision ID: c1e9b7f4d2a6
Revises: b5f1d7a3e9c2
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c1e9b7f4d2a6"
down_revision: str | None = "b5f1d7a3e9c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The table may exist already, created by create_all in demo or sandbox mode.
    if not sa.inspect(op.get_bind()).has_table("closed_stores"):
        op.create_table(
            "closed_stores",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("closed_by", sa.String(), nullable=False),
            sa.Column("closed_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.ForeignKeyConstraint(["closed_by"], ["users.user_id"]),
        )
        op.create_index("ix_closed_stores_merchant_id", "closed_stores", ["merchant_id"], unique=True)


def downgrade() -> None:
    op.drop_table("closed_stores")
