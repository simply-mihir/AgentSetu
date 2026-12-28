"""add_gst

Revision ID: d2f7b4c8e6a3
Revises: c9e5a3d1f7b8
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2f7b4c8e6a3"
down_revision: str | None = "c9e5a3d1f7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables may exist already, created by create_all in demo or sandbox mode.
    tables = sa.inspect(op.get_bind())
    if not tables.has_table("store_tax"):
        op.create_table(
            "store_tax",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("gstin", sa.String(), nullable=False),
            sa.Column("legal_name", sa.String(), nullable=False),
            sa.Column("address", sa.String(), nullable=False),
            sa.Column("invoice_prefix", sa.String(), nullable=False),
            sa.Column("default_rate_bp", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("merchant_id"),
        )
    if not tables.has_table("product_tax"):
        op.create_table(
            "product_tax",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("product_id", sa.String(), nullable=False),
            sa.Column("rate_bp", sa.Integer(), nullable=True),
            sa.Column("hsn_code", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("merchant_id", "product_id", name="uq_product_tax"),
        )
        op.create_index("ix_product_tax_merchant_id", "product_tax", ["merchant_id"])
    if not tables.has_table("tax_documents"):
        op.create_table(
            "tax_documents",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("transaction_id", sa.String(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False),
            sa.Column("year", sa.String(), nullable=False),
            sa.Column("serial", sa.Integer(), nullable=False),
            sa.Column("number", sa.String(), nullable=False),
            sa.Column("issued_at", sa.DateTime(), nullable=False),
            sa.Column("cancelled", sa.Boolean(), nullable=False),
            sa.Column("data_json", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.ForeignKeyConstraint(["transaction_id"], ["transactions.transaction_id"]),
            sa.UniqueConstraint("merchant_id", "kind", "year", "serial", name="uq_tax_document_serial"),
            sa.UniqueConstraint("transaction_id", "kind", name="uq_tax_document_order"),
        )
        op.create_index("ix_tax_documents_merchant_id", "tax_documents", ["merchant_id"])
        op.create_index("ix_tax_documents_transaction_id", "tax_documents", ["transaction_id"])


def downgrade() -> None:
    op.drop_table("tax_documents")
    op.drop_table("product_tax")
    op.drop_table("store_tax")
