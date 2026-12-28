"""Close a store for good."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from errors import APIError
from models.user import User
from routes.auth import Password, pwd_context
from services import closing, team
from utils.rate_limit import limiter

router = APIRouter()


class CloseStore(BaseModel):
    password: Password


@router.get("/{merchant_id}/closing", summary="What has to happen before you can close your store")
def get_problems(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    team.require_owner(session, merchant_id, user)
    return {"problems": closing.problems(session, merchant_id)}


@router.post("/{merchant_id}/close", summary="Close your store for good, after checking your password")
@limiter.limit("5/minute")
def close(
    request: Request, merchant_id: str, body: CloseStore,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    """Its catalog, bank account and team are removed. Orders and invoices are kept."""
    team.require_owner(session, merchant_id, user)
    if not pwd_context.verify(body.password, user.hashed_password):
        raise APIError("INVALID_CREDENTIALS", "Your password is not correct.", 400)
    closing.close(session, user, merchant_id)
    return {"success": True}
