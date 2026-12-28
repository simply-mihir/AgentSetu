"""Two-step sign-in: a code from an authenticator app besides the password."""
from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class TwoStep(SQLModel, table=True):
    __tablename__ = "two_step"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="users.user_id", unique=True, index=True)
    secret: str  # encrypted
    enabled_at: NaiveDatetime | None = None  # none until the first code was entered
    last_step: int = 0  # the 30 seconds of the last code used, so no code works twice
    failures: int = 0
    locked_until: NaiveDatetime | None = None
    created_at: NaiveDatetime = Field(default_factory=utc_now)


class RecoveryCode(SQLModel, table=True):
    """Replaces the app once, for someone who lost their phone. Deleted when used."""
    __tablename__ = "recovery_codes"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="users.user_id", index=True)
    code_hash: str = Field(unique=True)  # SHA-256
