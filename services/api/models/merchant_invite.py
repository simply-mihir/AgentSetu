"""Single-use links that let someone join a store."""

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class MerchantInvite(SQLModel, table=True):
    __tablename__ = "merchant_invites"

    id: int | None = Field(default=None, primary_key=True)
    token_hash: str = Field(unique=True, index=True)  # SHA-256; the raw token exists only in the link
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    role: str  # a MerchantUserRole, as plain text
    created_by: str = Field(foreign_key="users.user_id")
    expires_at: NaiveDatetime
    used_at: NaiveDatetime | None = None
    created_at: NaiveDatetime = Field(default_factory=utc_now)
