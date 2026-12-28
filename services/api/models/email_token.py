"""Single-use links sent by email, to reset a password or confirm an address."""

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class EmailTokenPurpose:
    """Plain strings, so adding one never needs a PostgreSQL enum migration."""
    RESET_PASSWORD = "RESET_PASSWORD"
    VERIFY_EMAIL = "VERIFY_EMAIL"


class EmailToken(SQLModel, table=True):
    __tablename__ = "email_tokens"

    id: int | None = Field(default=None, primary_key=True)
    token_hash: str = Field(unique=True, index=True)  # SHA-256; the raw token exists only in the email
    user_id: str = Field(foreign_key="users.user_id", index=True)
    purpose: str
    email: str  # the address it was sent to
    expires_at: NaiveDatetime
    used_at: NaiveDatetime | None = None
    created_at: NaiveDatetime = Field(default_factory=utc_now)
