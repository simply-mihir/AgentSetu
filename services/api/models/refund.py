"""Refund model — at most one per paid transaction, for all or part of the amount."""
import uuid

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class RefundStatus:
    """Plain strings, so adding a status never needs a PostgreSQL enum migration."""
    REQUESTED = "REQUESTED"    # waiting for the merchant
    PROCESSED = "PROCESSED"    # accepted by the payment provider
    REJECTED = "REJECTED"      # declined by the merchant
    FAILED = "FAILED"          # provider refused; can be requested again


class Refund(SQLModel, table=True):
    __tablename__ = "refunds"

    id: int | None = Field(default=None, primary_key=True)
    refund_id: str = Field(
        default_factory=lambda: f"rfnd_{uuid.uuid4().hex[:12]}",
        unique=True,
        index=True,
    )
    transaction_id: str = Field(foreign_key="transactions.transaction_id", unique=True, index=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    buyer_id: str = Field(foreign_key="users.user_id", index=True)

    amount_inr: int
    reason: str = ""
    status: str = Field(default=RefundStatus.REQUESTED, index=True)
    provider_refund_id: str | None = Field(default=None, index=True)
    decided_by: str | None = None      # user_id, or "policy" for automatic refunds
    decision_note: str = ""

    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)
