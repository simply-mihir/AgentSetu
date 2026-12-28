"""add_audit_seals

Revision ID: e8c4b1f6a9d3
Revises: d3a7f5c2e8b1
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e8c4b1f6a9d3"
down_revision: str | None = "d3a7f5c2e8b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The table may exist already, created by create_all in demo or sandbox mode.
    if not sa.inspect(op.get_bind()).has_table("audit_seals"):
        op.create_table(
            "audit_seals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("event_id", sa.String(), nullable=False, unique=True),
            sa.Column("transaction_id", sa.String(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("digest", sa.String(), nullable=False),
            sa.Column("seal", sa.String(), nullable=False),
            sa.Column("key_id", sa.String(), nullable=False),
            sa.Column("redaction", sa.String(), nullable=True),
            sa.ForeignKeyConstraint(["event_id"], ["audit_events.event_id"]),
            sa.UniqueConstraint("transaction_id", "position", name="uq_audit_seal_position"),
        )


def downgrade() -> None:
    op.drop_table("audit_seals")
