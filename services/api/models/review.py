"""What buyers think of a product, and what they saved for later."""
import uuid

from pydantic import NaiveDatetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class Review(SQLModel, table=True):
    """One per buyer and product, written after the product arrived."""
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("user_id", "merchant_id", "product_id", name="uq_review"),)

    id: int | None = Field(default=None, primary_key=True)
    review_id: str = Field(default_factory=lambda: f"rev_{uuid.uuid4().hex[:12]}", unique=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    product_id: str = Field(index=True)
    user_id: str = Field(foreign_key="users.user_id", index=True)
    rating: int  # 1 to 5
    comment: str = ""
    reply: str = ""  # from the store
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class ProductRating(SQLModel, table=True):
    """The sum of a product's reviews. Sizes and colours of one thing share theirs."""
    __tablename__ = "product_ratings"
    __table_args__ = (UniqueConstraint("merchant_id", "product_id", name="uq_product_rating"),)

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    product_id: str
    review_count: int
    average: float


class WishlistItem(SQLModel, table=True):
    __tablename__ = "wishlist_items"
    __table_args__ = (UniqueConstraint("user_id", "merchant_id", "product_id", name="uq_wishlist_item"),)

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="users.user_id", index=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id")
    product_id: str
    price_inr: int  # when it was saved
    created_at: NaiveDatetime = Field(default_factory=utc_now)
