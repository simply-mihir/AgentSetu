"""
FastAPI authentication dependencies.
Import get_current_user, require_merchant_access, etc. in route handlers.
"""
import logging

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from auth.jwt import decode_access_token, password_mark
from auth.revocation import is_revoked
from database import get_session
from models.agent_key import AgentKey
from models.merchant_user import MerchantUser
from models.user import User, UserRole, UserStatus

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


def _get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User | None:
    """Returns the authenticated User or None (does not raise)."""
    if not credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload:
        return None
    user_id = payload.get("sub")
    if not user_id or is_revoked(payload.get("jti", ""), user_id, payload.get("iat", 0)):
        return None
    user = session.exec(select(User).where(User.user_id == user_id)).first()
    if not user or user.status != UserStatus.ACTIVE:
        return None
    # Tokens from before this check have no mark. They expire within a day.
    if payload.get("pwd", password_mark(user.hashed_password)) != password_mark(user.hashed_password):
        return None
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User:
    """Raises 401 if not authenticated."""
    user = _get_optional_user(credentials, session)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "AUTH_REQUIRED", "message": "Authentication required."}},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User | None:
    """Returns User or None — for endpoints that work both authenticated and anonymous."""
    return _get_optional_user(credentials, session)


def get_agent_caller(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> tuple[User | None, AgentKey | None]:
    """For MCP only: a person's token, an agent key, or nobody. No other route accepts agent keys."""
    from services import agent_keys  # services import this module
    if credentials and credentials.credentials.startswith(agent_keys.PREFIX):
        return agent_keys.find_caller(session, credentials.credentials) or (None, None)
    return _get_optional_user(credentials, session), None


def require_role(*roles: UserRole):
    """Dependency factory: raises 403 if user doesn't have one of the specified roles."""
    def _check(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"error": {"code": "FORBIDDEN", "message": "Insufficient role."}},
            )
        return user
    return _check


def get_merchant_access(merchant_id: str, user: User, session: Session) -> MerchantUser:
    """
    Verify user has access to merchant_id.
    PLATFORM_ADMIN bypasses the check.
    Raises 403 if no access.
    """
    if user.role == UserRole.PLATFORM_ADMIN:
        # Admins have read access everywhere; return a virtual ADMIN membership
        return MerchantUser(merchant_id=merchant_id, user_id=user.user_id, role="ADMIN")

    membership = session.exec(
        select(MerchantUser).where(
            MerchantUser.merchant_id == merchant_id,
            MerchantUser.user_id == user.user_id,
        )
    ).first()

    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "FORBIDDEN", "message": "No access to this merchant."}},
        )
    return membership


def assert_merchant_owner_or_admin(merchant_id: str, user: User, session: Session):
    """Raises 403 unless user is OWNER or ADMIN of merchant_id (or platform admin)."""
    membership = get_merchant_access(merchant_id, user, session)
    if membership.role not in ("OWNER", "ADMIN") and user.role != UserRole.PLATFORM_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "FORBIDDEN", "message": "Only merchant owner/admin can perform this action."}},
        )
