"""
Authentication routes — signup, login, me, logout, refresh.
Passwords are hashed with argon2 via passlib. Tokens are JWTs.

Phase 12 hardening:
- Login rate limiting (5/minute per IP)
- Logout / token revocation (JTI blocklist)
- Password strength validation

L8: Refresh token rotation with family-based compromise detection.
"""
import logging
import re
import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from auth.dependencies import get_current_user
from auth.jwt import (
    REFRESH_TOKEN_EXPIRY_DAYS,
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    password_mark,
)
from auth.revocation import revoke_jti, revoke_user
from config import settings
from database import get_session, run_update
from errors import APIError, ErrorCode
from models.email_token import EmailTokenPurpose
from models.merchant_user import MerchantUser
from models.refresh_token import RefreshToken
from models.user import BuyerProfile, User, UserRole, UserStatus
from services import account, account_email, agent_keys, demo, two_step
from utils.rate_limit import limiter
from utils.time import utc_now

router = APIRouter()
logger = logging.getLogger(__name__)
# N4 FIX: Redis-backed JTI revocation (falls back to in-memory if Redis unavailable)
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


# Argon2 is slow by design, so an unbounded password would be a cheap way to burn CPU.
Password = Annotated[str, Field(max_length=128)]


class SignupRequest(BaseModel):
    email: str = Field(max_length=254)
    password: Password
    display_name: str = Field(default="", max_length=100)
    role: str = "BUYER"

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        value = value.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", value):
            raise ValueError("Enter a valid email address")
        return value


class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)


class PasswordChange(BaseModel):
    current_password: Password
    new_password: Password


class AccountDeletion(BaseModel):
    password: Password


class ForgotPassword(BaseModel):
    email: str = Field(max_length=254)


class PasswordReset(BaseModel):
    token: str = Field(max_length=200)
    new_password: Password


class EmailConfirmation(BaseModel):
    token: str = Field(max_length=200)


class LoginRequest(BaseModel):
    email: str
    password: Password
    code: str = Field(default="", max_length=40)  # only with two-step sign-in


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    user_id: str
    role: str
    display_name: str


def _validate_password(password: str) -> list[str]:
    """Phase 12: Basic password strength checks."""
    issues = []
    if len(password) < 8:
        issues.append("Password must be at least 8 characters")
    if not any(c.isupper() for c in password):
        issues.append("Password must contain at least one uppercase letter")
    if not any(c.isdigit() for c in password):
        issues.append("Password must contain at least one digit")
    return issues


def _issue_refresh_token(session: Session, user: User, device_info: str = "") -> str:
    """Create a new refresh token for a user. Returns the RAW token (send to client).
    Only the SHA-256 hash is stored in the DB."""
    raw_token = generate_refresh_token()
    token_hash = hash_refresh_token(raw_token)

    rt = RefreshToken(
        token_hash=token_hash,
        user_id=user.user_id,
        device_info=device_info,
        expires_at=utc_now() + timedelta(days=REFRESH_TOKEN_EXPIRY_DAYS),
    )
    session.add(rt)
    session.flush()  # caller commits
    return raw_token


def _access_token(user: User) -> str:
    return create_access_token(subject=user.user_id, role=user.role, extra={
        "jti": uuid.uuid4().hex, "pwd": password_mark(user.hashed_password),
    })


def _start_session(request: Request, session: Session, user: User) -> TokenResponse:
    """Issue an access token and a refresh token for a verified user, and commit."""
    token = _access_token(user)
    raw_refresh = _issue_refresh_token(session, user, device_info=request.headers.get("User-Agent", "")[:200])
    session.commit()
    return TokenResponse(
        access_token=token,
        refresh_token=raw_refresh,
        user_id=user.user_id,
        role=user.role,
        display_name=user.display_name,
    )


def _change_password(session: Session, user: User, new_password: str) -> None:
    """Set a new password, sign out every device and revoke all agent keys. Caller commits."""
    issues = _validate_password(new_password)
    if issues:
        raise APIError("WEAK_PASSWORD", "; ".join(issues), 400)
    user.hashed_password = pwd_context.hash(new_password)
    user.updated_at = utc_now()
    session.add(user)
    _revoke_refresh_tokens(session, user)
    agent_keys.revoke_all(session, user.user_id)
    revoke_user(user.user_id, ttl_seconds=settings.access_token_expire_minutes * 60)
    account_email.notify_password_changed(session, user)


def _revoke_refresh_tokens(session: Session, user: User) -> int:
    """No device can renew its access token any more. Caller commits."""
    return run_update(
        session,
        update(RefreshToken)
        .where(RefreshToken.user_id == user.user_id, RefreshToken.is_revoked.is_(False))
        .values(is_revoked=True, revoked_at=utc_now())
    )


def _revoke_token_family(session: Session, family_id: str) -> int:
    """Revoke ALL tokens in a family (compromise detection). Returns count revoked."""
    tokens = session.exec(
        select(RefreshToken).where(
            RefreshToken.family_id == family_id,
            RefreshToken.is_revoked.is_(False),
        )
    ).all()
    now = utc_now()
    for t in tokens:
        t.is_revoked = True
        t.revoked_at = now
        session.add(t)
    session.flush()
    return len(tokens)


@router.post("/signup", response_model=TokenResponse, summary="Create a new account")
@limiter.limit("10/minute")
def signup(request: Request, body: SignupRequest, session: Session = Depends(get_session)):
    # Phase 12: Password validation
    pw_issues = _validate_password(body.password)
    if pw_issues:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "WEAK_PASSWORD", "message": "; ".join(pw_issues)}},
        )

    # Validate role
    allowed_roles = {r.value for r in UserRole} - {"PLATFORM_ADMIN"}
    role = body.role.upper()
    if role not in allowed_roles:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "INVALID_ROLE", "message": f"Role must be one of {allowed_roles}"}},
        )

    # Check duplicate email
    existing = session.exec(select(User).where(User.email == body.email.strip().lower())).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail={"error": {"code": "EMAIL_TAKEN", "message": "Email already registered."}},
        )

    user = User(
        email=body.email.lower(),
        display_name=body.display_name or body.email.split("@")[0],
        hashed_password=pwd_context.hash(body.password),
        role=UserRole(role),
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:  # the same email signed up a moment ago
        session.rollback()
        raise APIError("EMAIL_TAKEN", "Email already registered.", 409) from None
    # Every account can buy, so every account has spending limits.
    session.add(BuyerProfile(user_id=user.user_id))
    account_email.send_verification(session, user)
    logger.info(f"New user signed up: {user.user_id} ({user.role})")
    return _start_session(request, session, user)


class DemoRequest(BaseModel):
    role: Literal["buyer", "store"] = "buyer"


@router.post("/demo", response_model=TokenResponse, summary="Start a throwaway session (demo mode only)")
@limiter.limit("10/minute")
def demo_session(request: Request, body: DemoRequest | None = None, session: Session = Depends(get_session)):
    """A real account with a random password nobody knows, so every feature works as usual.
    As a store, it owns one with a month of invented sales, and can also buy from it."""
    if not settings.is_demo:
        raise APIError(ErrorCode.NOT_FOUND, "Not found.", 404)
    with_store = body is not None and body.role == "store"
    user = User(
        email=f"demo-{uuid.uuid4().hex[:12]}@demo.invalid",
        display_name="Demo Store" if with_store else "Demo Buyer",
        hashed_password=pwd_context.hash(uuid.uuid4().hex),
        role=UserRole.MERCHANT_OWNER if with_store else UserRole.BUYER,
    )
    session.add(user)
    session.flush()
    session.add(BuyerProfile(user_id=user.user_id))
    if with_store:
        demo.create_store(session, user)
    demo.restock(session)
    return _start_session(request, session, user)


@router.post("/login", response_model=TokenResponse, summary="Login and get access token")
@limiter.limit("5/minute")
def login(request: Request, body: LoginRequest, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == body.email.strip().lower())).first()

    if not user:
        pwd_context.dummy_verify()  # same delay as a real check, so timing doesn't reveal which emails exist
    if not user or not pwd_context.verify(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."}},
        )

    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "ACCOUNT_SUSPENDED", "message": "Account is suspended."}},
        )

    two_step.check_sign_in(session, user, body.code)
    logger.info(f"User logged in: {user.user_id}")
    return _start_session(request, session, user)


@router.post("/logout", summary="Revoke current access token and all refresh tokens")
def logout(
    user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    session: Session = Depends(get_session),
):
    """N4 FIX: Logout by revoking the current token's JTI via Redis-backed store.
    L8: Also revokes ALL active refresh tokens for this user."""
    from auth.jwt import decode_access_token
    payload = decode_access_token(credentials.credentials)
    if payload and payload.get("jti"):
        # Calculate remaining TTL so Redis auto-cleans expired revocations
        import time
        exp = payload.get("exp", 0)
        remaining = max(int(exp - time.time()), 60)  # at least 60s
        revoke_jti(payload["jti"], ttl_seconds=remaining)
        logger.info(f"Token revoked for user {user.user_id} (jti={payload['jti']}, ttl={remaining}s)")

    # L8: Revoke all active refresh tokens for this user
    count = _revoke_refresh_tokens(session, user)
    session.commit()
    logger.info(f"Logout: revoked {count} refresh tokens for user {user.user_id}")

    return {"success": True, "message": "Token revoked."}


@router.post("/refresh", response_model=TokenResponse, summary="Rotate refresh token")
@limiter.limit("10/minute")
def refresh_token_endpoint(
    request: Request,
    body: RefreshRequest,
    session: Session = Depends(get_session),
):
    """L8: Refresh token rotation with family-based compromise detection.

    Client sends the raw refresh token. If valid:
    1. Old refresh token is revoked (single-use).
    2. New refresh + access tokens are issued in the same family.
    3. If the old token was ALREADY revoked (replay attack), the ENTIRE family is revoked.
    """
    token_hash = hash_refresh_token(body.refresh_token)

    stored = session.exec(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).first()

    if not stored:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "INVALID_REFRESH_TOKEN", "message": "Refresh token not recognised."}},
        )

    # ── Compromise detection: if this token was already revoked, someone replayed it ──
    if stored.is_revoked:
        family_count = _revoke_token_family(session, stored.family_id)
        session.commit()
        logger.warning(
            f"REFRESH TOKEN REUSE DETECTED — user={stored.user_id} family={stored.family_id} "
            f"revoked {family_count} tokens in family"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "TOKEN_REUSE_DETECTED", "message": "Suspicious activity — all sessions revoked. Please log in again."}},
        )

    # ── Expired? ──
    if stored.expires_at < utc_now():
        stored.is_revoked = True
        stored.revoked_at = utc_now()
        session.add(stored)
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "REFRESH_TOKEN_EXPIRED", "message": "Refresh token expired. Please log in again."}},
        )

    # ── Look up the user ──
    user = session.exec(select(User).where(User.user_id == stored.user_id)).first()
    if not user or user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "ACCOUNT_UNAVAILABLE", "message": "Account is suspended or deleted."}},
        )

    # ── Rotate: revoke old, issue new in the SAME family ──
    # Conditional update, so one token can never be exchanged twice at the same time.
    rotated = run_update(
        session,
        update(RefreshToken)
        .where(RefreshToken.token_hash == token_hash, RefreshToken.is_revoked.is_(False))
        .values(is_revoked=True, revoked_at=utc_now())
    )
    if not rotated:
        raise APIError("INVALID_REFRESH_TOKEN", "Refresh token was just used.", 401)

    # New refresh token inherits the family_id
    raw_new = generate_refresh_token()
    new_rt = RefreshToken(
        token_hash=hash_refresh_token(raw_new),
        user_id=user.user_id,
        family_id=stored.family_id,  # same family for compromise detection
        device_info=request.headers.get("User-Agent", "")[:200],
        expires_at=utc_now() + timedelta(days=REFRESH_TOKEN_EXPIRY_DAYS),
    )
    session.add(new_rt)

    # New access token
    access = _access_token(user)

    session.commit()
    logger.info(f"Refresh token rotated for user {user.user_id} (family={stored.family_id})")

    return TokenResponse(
        access_token=access,
        refresh_token=raw_new,
        user_id=user.user_id,
        role=user.role,
        display_name=user.display_name,
    )


@router.get("/me", summary="Get current authenticated user")
def me(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    memberships = session.exec(
        select(MerchantUser).where(MerchantUser.user_id == user.user_id)
    ).all()
    return {
        "user_id": user.user_id,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "status": user.status,
        "email_verified": user.email_verified,
        "merchant_memberships": [
            {"merchant_id": m.merchant_id, "role": m.role}
            for m in memberships
        ],
    }


@router.patch("/me", summary="Update your profile")
def update_profile(
    body: ProfileUpdate, user: User = Depends(get_current_user), session: Session = Depends(get_session),
):
    user.display_name = body.display_name.strip() or user.display_name
    user.updated_at = utc_now()
    session.add(user)
    session.commit()
    return {"user_id": user.user_id, "display_name": user.display_name}


@router.post("/change-password", response_model=TokenResponse, summary="Change password and sign out other devices")
@limiter.limit("5/minute")
def change_password(
    request: Request,
    body: PasswordChange,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not pwd_context.verify(body.current_password, user.hashed_password):
        raise APIError("INVALID_CREDENTIALS", "Your current password is not correct.", 400)
    _change_password(session, user, body.new_password)
    logger.info(f"Password changed for user {user.user_id}")
    return _start_session(request, session, user)


@router.post("/delete-account", summary="Delete your account and personal data")
@limiter.limit("5/minute")
def delete_account(
    request: Request,
    body: AccountDeletion,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Refused while an order is unpaid, on its way or being refunded, and for the owner of a store."""
    if not pwd_context.verify(body.password, user.hashed_password):
        raise APIError("INVALID_CREDENTIALS", "Your password is not correct.", 400)
    account.delete_account(session, user, pwd_context.hash(uuid.uuid4().hex))
    return {"success": True}


def _require_email() -> None:
    if not settings.email_configured:
        raise APIError("EMAIL_NOT_CONFIGURED", "This server cannot send email. Please contact support.", 503)


@router.post("/forgot-password", status_code=202, summary="Email a link to choose a new password")
@limiter.limit("5/minute")
def forgot_password(
    request: Request, body: ForgotPassword, background: BackgroundTasks, session: Session = Depends(get_session),
):
    """The answer is the same whether or not the account exists."""
    _require_email()
    background.add_task(account_email.send_reset_link, session.get_bind(), body.email)
    return {"message": "If that address has an account, a link is on its way."}


@router.post("/reset-password", summary="Choose a new password with an emailed link")
@limiter.limit("10/minute")
def reset_password(request: Request, body: PasswordReset, session: Session = Depends(get_session)):
    user = account_email.use_token(session, body.token, EmailTokenPurpose.RESET_PASSWORD)
    _change_password(session, user, body.new_password)  # a weak password leaves the link unused
    session.commit()
    logger.info(f"Password reset for user {user.user_id}")
    return {"success": True}


@router.post("/verify-email", summary="Confirm an email address with an emailed link")
@limiter.limit("10/minute")
def verify_email(request: Request, body: EmailConfirmation, session: Session = Depends(get_session)):
    account_email.use_token(session, body.token, EmailTokenPurpose.VERIFY_EMAIL)
    session.commit()
    return {"success": True}


@router.post("/resend-verification", status_code=202, summary="Email a new confirmation link")
@limiter.limit("5/minute")
def resend_verification(
    request: Request, user: User = Depends(get_current_user), session: Session = Depends(get_session),
):
    _require_email()
    if user.email_verified:
        return {"message": "Your address is already confirmed."}
    if not account_email.send_verification(session, user):
        raise APIError(ErrorCode.RATE_LIMITED, "Several emails were sent already. Check your spam folder, or try again in an hour.", 429)
    session.commit()
    return {"message": "A new link is on its way."}
