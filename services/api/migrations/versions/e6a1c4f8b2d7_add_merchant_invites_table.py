"""add_merchant_invites_table

Revision ID: e6a1c4f8b2d7
Revises: d5f9b3e7a2c4
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e6a1c4f8b2d7"
down_revision: str | None = "d5f9b3e7a2c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("merchant_invites"):
        return  # already created by create_all in demo or sandbox mode
    op.create_table(
        "merchant_invites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("merchant_id", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"]),
    )
    op.create_index("ix_merchant_invites_token_hash", "merchant_invites", ["token_hash"], unique=True)
    op.create_index("ix_merchant_invites_merchant_id", "merchant_invites", ["merchant_id"])


def downgrade() -> None:
    op.drop_table("merchant_invites")
