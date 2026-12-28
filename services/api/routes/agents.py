"""Agent keys: buyers give an AI agent access, with limits, and take it away again."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from errors import APIError
from models.user import User
from routes.auth import Password, pwd_context
from routes.buyers import MAX_LIMIT
from services import agent_keys
from utils.rate_limit import limiter

router = APIRouter()


class NewAgentKey(BaseModel):
    name: str = Field(max_length=60)
    max_order_inr: int = Field(ge=1, le=MAX_LIMIT)
    daily_limit_inr: int = Field(ge=1, le=MAX_LIMIT)
    can_approve: bool = False
    password: Password

    @field_validator("name")
    @classmethod
    def _named(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Give the agent a name")
        return value.strip()

    @model_validator(mode="after")
    def _ordered(self):
        if self.daily_limit_inr < self.max_order_inr:
            raise ValueError("The daily limit must be at least the limit per order")
        return self


@router.get("/keys", summary="Your active agent keys")
def list_keys(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return {"keys": [agent_keys.key_dict(key) for key in agent_keys.active_keys(session, user)]}


@router.post("/keys", summary="Create an agent key, after checking your password")
@limiter.limit("5/minute")
def create_key(
    request: Request, body: NewAgentKey,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    """The answer is the only place where the key itself appears."""
    if not pwd_context.verify(body.password, user.hashed_password):
        raise APIError("INVALID_CREDENTIALS", "Your password is not correct.", 400)
    return agent_keys.create_key(
        session, user, body.name, body.max_order_inr, body.daily_limit_inr, body.can_approve)


@router.delete("/keys/{key_id}", summary="Revoke an agent key at once")
def revoke_key(key_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    agent_keys.revoke_key(session, user, key_id)
    return {"success": True}
