"""What is in an order, and what a buyer has put aside for later."""
from pydantic import NaiveDatetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class OrderLine(SQLModel, table=True):
    """One product of an order, with the name and price it was ordered at."""
    __tablename__ = "order_lines"
    __table_args__ = (UniqueConstraint("transaction_id", "product_id", name="uq_order_line"),)

    id: int | None = Field(default=None, primary_key=True)
    transaction_id: str = Field(foreign_key="transactions.transaction_id", index=True)
    product_id: str
    name: str
    quantity: int
    unit_price_inr: int


class BasketItem(SQLModel, table=True):
    __tablename__ = "basket_items"
    __table_args__ = (UniqueConstraint("user_id", "merchant_id", "product_id", name="uq_basket_item"),)

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="users.user_id", index=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id")
    product_id: str
    quantity: int
    created_at: NaiveDatetime = Field(default_factory=utc_now)
