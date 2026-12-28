"""Stores that were closed for good. The merchant row stays, because orders and invoices point to it."""
from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class ClosedStore(SQLModel, table=True):
    __tablename__ = "closed_stores"

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", unique=True, index=True)
    closed_by: str = Field(foreign_key="users.user_id")
    closed_at: NaiveDatetime = Field(default_factory=utc_now)
