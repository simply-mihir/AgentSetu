"""What the platform owes its stores. Buyers pay the platform, which passes the money on by bank transfer."""
import uuid

from pydantic import NaiveDatetime
from sqlalchemy import Index, text
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class PayoutAccount(SQLModel, table=True):
    """The bank account a store wants its money in."""
    __tablename__ = "payout_accounts"

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", unique=True)
    holder_name: str
    ifsc: str
    account_encrypted: str
    last4: str
    updated_by: str
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class OrderFee(SQLModel, table=True):
    """The platform's share of an order, as it was when the buyer paid. Orders without a row are free of it."""
    __tablename__ = "order_fees"

    id: int | None = Field(default=None, primary_key=True)
    transaction_id: str = Field(foreign_key="transactions.transaction_id", unique=True)
    rate_bp: int  # hundredths of a percent, of what is left after refunds


class PayoutStatus:
    PENDING = "PENDING"      # reserved; the transfer is being made
    PAID = "PAID"
    CANCELLED = "CANCELLED"  # nothing was transferred


class Payout(SQLModel, table=True):
    __tablename__ = "payouts"
    __table_args__ = (
        # One at a time per store, so two people cannot pay the same money twice.
        Index("uq_payout_pending", "merchant_id", unique=True,
              sqlite_where=text("status = 'PENDING'"), postgresql_where=text("status = 'PENDING'")),
    )

    id: int | None = Field(default=None, primary_key=True)
    payout_id: str = Field(default_factory=lambda: f"pout_{uuid.uuid4().hex[:12]}", unique=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    amount_inr: int
    status: str = PayoutStatus.PENDING
    destination: str  # without the full account number
    reference: str = ""  # the bank's number for the transfer (UTR)
    created_by: str  # a user, or "agentsetu" for an automatic payout
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    settled_at: NaiveDatetime | None = None
