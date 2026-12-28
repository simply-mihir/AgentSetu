"""add_reviews_and_wishlists

Revision ID: f3c8a2e7d9b4
Revises: e6a1c9f3b5d2
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3c8a2e7d9b4"
down_revision: str | None = "e6a1c9f3b5d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables may exist already, created by create_all in demo or sandbox mode.
    tables = sa.inspect(op.get_bind())
    if not tables.has_table("reviews"):
        op.create_table(
            "reviews",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("review_id", sa.String(), nullable=False),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("product_id", sa.String(), nullable=False),
            sa.Column("user_id", sa.String(), nullable=False),
            sa.Column("rating", sa.Integer(), nullable=False),
            sa.Column("comment", sa.String(), nullable=False),
            sa.Column("reply", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.user_id"]),
            sa.UniqueConstraint("review_id"),
            sa.UniqueConstraint("user_id", "merchant_id", "product_id", name="uq_review"),
        )
        for column in ("merchant_id", "product_id", "user_id"):
            op.create_index(f"ix_reviews_{column}", "reviews", [column])
    if not tables.has_table("product_ratings"):
        op.create_table(
            "product_ratings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("product_id", sa.String(), nullable=False),
            sa.Column("review_count", sa.Integer(), nullable=False),
            sa.Column("average", sa.Float(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.UniqueConstraint("merchant_id", "product_id", name="uq_product_rating"),
        )
        op.create_index("ix_product_ratings_merchant_id", "product_ratings", ["merchant_id"])
    if not tables.has_table("wishlist_items"):
        op.create_table(
            "wishlist_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(), nullable=False),
            sa.Column("merchant_id", sa.String(), nullable=False),
            sa.Column("product_id", sa.String(), nullable=False),
            sa.Column("price_inr", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["merchant_id"], ["merchants.merchant_id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.user_id"]),
            sa.UniqueConstraint("user_id", "merchant_id", "product_id", name="uq_wishlist_item"),
        )
        op.create_index("ix_wishlist_items_user_id", "wishlist_items", ["user_id"])


def downgrade() -> None:
    op.drop_table("wishlist_items")
    op.drop_table("product_ratings")
    op.drop_table("reviews")
