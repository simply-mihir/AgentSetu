"""Keys that let one AI agent shop for a buyer, within limits of its own."""
import uuid

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class AgentKey(SQLModel, table=True):
    __tablename__ = "agent_keys"

    id: int | None = Field(default=None, primary_key=True)
    key_id: str = Field(default_factory=lambda: f"agk_{uuid.uuid4().hex[:12]}", unique=True, index=True)
    user_id: str = Field(foreign_key="users.user_id", index=True)
    name: str
    key_hash: str = Field(unique=True, index=True)  # SHA-256; the raw key is shown once
    last_four: str

    # On top of the buyer's own limits: the lower one counts.
    max_order_inr: int
    daily_limit_inr: int
    can_approve: bool = False  # may record the buyer's yes; otherwise the buyer approves in the app

    created_at: NaiveDatetime = Field(default_factory=utc_now)
    last_used_at: NaiveDatetime | None = None
    revoked_at: NaiveDatetime | None = None


class AgentOrder(SQLModel, table=True):
    """Which key started an order. A key can reach only these."""
    __tablename__ = "agent_orders"

    id: int | None = Field(default=None, primary_key=True)
    transaction_id: str = Field(foreign_key="transactions.transaction_id", unique=True, index=True)
    key_id: str = Field(foreign_key="agent_keys.key_id", index=True)
