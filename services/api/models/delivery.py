"""Where an order goes and how far it got. One per order, in its own table."""

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class DeliveryStatus:
    """Plain strings, so adding a status never needs a PostgreSQL enum migration."""
    PENDING = "PENDING"        # address known, not sent yet
    SHIPPED = "SHIPPED"
    DELIVERED = "DELIVERED"


class Delivery(SQLModel, table=True):
    __tablename__ = "deliveries"

    id: int | None = Field(default=None, primary_key=True)
    transaction_id: str = Field(foreign_key="transactions.transaction_id", unique=True, index=True)
    buyer_id: str = Field(foreign_key="users.user_id", index=True)

    recipient_name: str
    phone: str
    line1: str
    line2: str = ""
    city: str
    state: str
    postal_code: str

    status: str = Field(default=DeliveryStatus.PENDING, index=True)
    carrier: str = ""
    tracking_number: str = ""
    tracking_url: str = ""
    shipped_at: NaiveDatetime | None = None
    delivered_at: NaiveDatetime | None = None

    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)
