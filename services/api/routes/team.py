"""Team routes: who works for a store, and the links that let people join."""
from typing import Literal

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel, Field
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from models.merchant_user import MerchantUserRole
from models.user import User
from services import team
from utils.numbers import MAX_NUMBER
from utils.rate_limit import limiter

router = APIRouter()


class RoleChoice(BaseModel):
    role: Literal[MerchantUserRole.ADMIN, MerchantUserRole.OPERATOR]


class InviteToken(BaseModel):
    token: str = Field(max_length=200)


@router.post("/team/preview", summary="See which store an invitation is for")
@limiter.limit("20/minute")
def preview_invite(request: Request, body: InviteToken, session: Session = Depends(get_session)):
    return team.preview_invite(session, body.token)


@router.post("/team/join", summary="Join a store with an invitation link")
@limiter.limit("20/minute")
def join(
    request: Request, body: InviteToken,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return team.join(session, user, body.token)


@router.get("/merchants/{merchant_id}/team", summary="People who work for a store")
def get_team(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return team.get_team(session, user, merchant_id)


@router.post("/merchants/{merchant_id}/team/invites", summary="Create a link that lets one person join")
@limiter.limit("20/minute")
def create_invite(
    request: Request, merchant_id: str, body: RoleChoice,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return team.create_invite(session, user, merchant_id, body.role)


@router.delete("/merchants/{merchant_id}/team/invites/{invite_id}", summary="Cancel an unused link")
def cancel_invite(
    merchant_id: str, invite_id: int = Path(ge=1, le=MAX_NUMBER),
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    team.cancel_invite(session, user, merchant_id, invite_id)
    return {"success": True}


@router.patch("/merchants/{merchant_id}/team/{user_id}", summary="Change someone's role")
def change_role(
    merchant_id: str, user_id: str, body: RoleChoice,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    team.change_role(session, user, merchant_id, user_id, body.role)
    return {"success": True}


@router.post("/merchants/{merchant_id}/team/{user_id}/make-owner", summary="Hand the store to someone in the team")
def make_owner(
    merchant_id: str, user_id: str,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    team.make_owner(session, user, merchant_id, user_id)
    return {"success": True}


@router.delete("/merchants/{merchant_id}/team/{user_id}", summary="Remove someone, or leave the store yourself")
def remove(
    merchant_id: str, user_id: str,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    team.remove(session, user, merchant_id, user_id)
    return {"success": True}
