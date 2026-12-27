"""Buyer spending controls. The policy engine reads these on every purchase."""
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from models.user import BuyerProfile, User
from services.purchase import get_buyer_profile, load_json, spent_today
from utils.time import utc_now

router = APIRouter()

MAX_LIMIT = 10_000_000


class BuyerPolicy(BaseModel):
    per_transaction_auto_limit_inr: int = Field(ge=0, le=MAX_LIMIT)
    approval_threshold_inr: int = Field(ge=0, le=MAX_LIMIT)
    daily_limit_inr: int = Field(ge=0, le=MAX_LIMIT)
    blocked_merchants: list[str] = Field(default=[], max_length=200)
    blocked_categories: list[str] = Field(default=[], max_length=200)

    @model_validator(mode="after")
    def _ordered(self):
        if self.approval_threshold_inr < self.per_transaction_auto_limit_inr:
            raise ValueError("The most you can approve must be at least the automatic limit")
        return self


def _serialize(session: Session, profile: BuyerProfile) -> dict:
    spent = spent_today(session, profile.user_id)
    return {
        "per_transaction_auto_limit_inr": profile.per_transaction_auto_limit_inr,
        "approval_threshold_inr": profile.approval_threshold_inr,
        "daily_limit_inr": profile.daily_limit_inr,
        "blocked_merchants": load_json(profile.blocked_merchants, []),
        "blocked_categories": load_json(profile.blocked_categories, []),
        "spent_today_inr": spent,
        "remaining_today_inr": max(0, profile.daily_limit_inr - spent),
    }


@router.get("/me/policy", summary="Your spending limits and today's usage")
def get_policy(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return _serialize(session, get_buyer_profile(session, user.user_id))


@router.put("/me/policy", summary="Update your spending limits")
def update_policy(
    body: BuyerPolicy, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    profile = get_buyer_profile(session, user.user_id)
    profile.per_transaction_auto_limit_inr = body.per_transaction_auto_limit_inr
    profile.approval_threshold_inr = body.approval_threshold_inr
    profile.daily_limit_inr = body.daily_limit_inr
    profile.blocked_merchants = json.dumps(sorted({m.strip() for m in body.blocked_merchants if m.strip()}))
    profile.blocked_categories = json.dumps(sorted({c.strip().lower() for c in body.blocked_categories if c.strip()}))
    profile.updated_at = utc_now()
    session.add(profile)
    session.commit()
    return _serialize(session, profile)
