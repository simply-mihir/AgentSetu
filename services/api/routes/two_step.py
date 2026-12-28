"""Two-step sign-in: turn it on and off, and get recovery codes."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from errors import APIError
from models.user import User
from routes.auth import Password, pwd_context
from services import two_step
from utils.rate_limit import limiter

router = APIRouter()


class PasswordCheck(BaseModel):
    password: Password


class CodeCheck(BaseModel):
    code: str = Field(max_length=40)


class FullCheck(PasswordCheck, CodeCheck):
    pass


def _check_password(user: User, password: str) -> None:
    if not pwd_context.verify(password, user.hashed_password):
        raise APIError("INVALID_CREDENTIALS", "Your password is not correct.", 400)


@router.get("", summary="Whether two-step sign-in is on")
def get_status(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return two_step.status(session, user)


@router.post("/start", summary="Get a secret for your authenticator app")
@limiter.limit("5/minute")
def start(
    request: Request, body: PasswordCheck,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    _check_password(user, body.password)
    return two_step.start(session, user)


@router.post("/confirm", summary="Turn it on with the first code. Returns recovery codes")
@limiter.limit("10/minute")
def confirm(
    request: Request, body: CodeCheck,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return {"recovery_codes": two_step.confirm(session, user, body.code)}


@router.post("/recovery-codes", summary="Replace your recovery codes")
@limiter.limit("5/minute")
def renew_codes(
    request: Request, body: FullCheck,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    _check_password(user, body.password)
    return {"recovery_codes": two_step.renew_codes(session, user, body.code)}


@router.post("/disable", summary="Turn it off")
@limiter.limit("5/minute")
def disable(
    request: Request, body: FullCheck,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    _check_password(user, body.password)
    two_step.disable(session, user, body.code)
    return {"success": True}
