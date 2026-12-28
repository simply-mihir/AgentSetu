"""What an order costs on top of its products, or less."""
from datetime import date

from pydantic import NaiveDatetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class StoreCharges(SQLModel, table=True):
    """A store without a row delivers for free."""
    __tablename__ = "store_charges"

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", unique=True)
    delivery_fee_inr: int = 0
    free_delivery_from_inr: int | None = None  # value of the products, before any discount


class DiscountCode(SQLModel, table=True):
    """Takes off `percent` or `amount_inr`; exactly one of them is set."""
    __tablename__ = "discount_codes"
    __table_args__ = (UniqueConstraint("merchant_id", "code", name="uq_discount_code"),)

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    code: str
    percent: int | None = None
    amount_inr: int | None = None
    max_discount_inr: int | None = None
    min_order_inr: int = 0
    max_uses: int | None = None
    once_per_buyer: bool = False
    last_day: date | None = None  # Indian calendar day, included
    created_at: NaiveDatetime = Field(default_factory=utc_now)


class OrderCharges(SQLModel, table=True):
    """How the amount of an order adds up. Orders from before have none: products only."""
    __tablename__ = "order_charges"

    id: int | None = Field(default=None, primary_key=True)
    transaction_id: str = Field(foreign_key="transactions.transaction_id", unique=True)
    items_inr: int
    delivery_inr: int = 0
    discount_inr: int = 0
    discount_code: str | None = None
