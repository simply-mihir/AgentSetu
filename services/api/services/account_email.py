"""Password reset and email confirmation links."""
import logging
from datetime import timedelta

from sqlalchemy.engine import Connection, Engine
from sqlmodel import Session, func, select, update

from auth.jwt import generate_refresh_token, hash_refresh_token
from config import settings
from database import run_update
from errors import APIError
from models.email_token import EmailToken, EmailTokenPurpose
from models.user import User, UserStatus
from services.mailer import queue_email
from utils.time import utc_now

logger = logging.getLogger(__name__)
P = EmailTokenPurpose

LIFETIME = {P.RESET_PASSWORD: timedelta(hours=1), P.VERIFY_EMAIL: timedelta(days=3)}
MAX_PER_HOUR = 3  # emails of one kind to one account, so nobody can flood an inbox


def _create_link(session: Session, user: User, purpose: str, page: str) -> str | None:
    """A new link, or None if this account was sent too many already. The caller commits."""
    recent = session.exec(
        select(func.count()).select_from(EmailToken).where(
            EmailToken.user_id == user.user_id, EmailToken.purpose == purpose,
            EmailToken.created_at > utc_now() - timedelta(hours=1),
        )
    ).one()
    if recent >= MAX_PER_HOUR:
        return None
    token = generate_refresh_token()
    session.add(EmailToken(
        token_hash=hash_refresh_token(token), user_id=user.user_id, purpose=purpose,
        email=user.email, expires_at=utc_now() + LIFETIME[purpose],
    ))
    # After "#", so the browser never sends it to a server, where it would end up in a log.
    return f"{settings.effective_frontend_url}/auth/{page}#token={token}"


def send_reset_link(engine: Engine | Connection, email: str) -> None:
    """
    Runs after the response was sent, with its own session: neither the answer
    nor how long it took tells the caller whether the account exists.
    """
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email.strip().lower())).first()
        if not user or user.status != UserStatus.ACTIVE:
            return
        link = _create_link(session, user, P.RESET_PASSWORD, "reset")
        if not link:
            return
        queue_email(session, user.email, "Reset your AgentSetu password", [
            f"Hi {user.display_name},",
            "Someone asked to reset the password of your AgentSetu account. If it was you, choose a new one with this link. It works once, for one hour.",
            "If it was not you, ignore this email. Your password stays the same.",
        ], ("Choose a new password", link))
        session.commit()


def send_verification(session: Session, user: User) -> bool:
    """Queue a confirmation email. The caller commits. False if too many were sent."""
    if not settings.email_configured or user.email_verified:
        return False
    link = _create_link(session, user, P.VERIFY_EMAIL, "verify")
    if not link:
        return False
    queue_email(session, user.email, "Confirm your email address", [
        f"Hi {user.display_name},",
        "Please confirm that this address is yours. The link works for three days.",
        "If you did not create an AgentSetu account, ignore this email.",
    ], ("Confirm my address", link))
    return True


def notify_password_changed(session: Session, user: User) -> None:
    queue_email(session, user.email, "Your AgentSetu password was changed", [
        f"Hi {user.display_name},",
        "The password of your account was just changed, and other devices were signed out.",
        "If this was not you, reset your password now.",
    ], ("Reset my password", f"{settings.effective_frontend_url}/auth/forgot"))


def use_token(session: Session, token: str, purpose: str) -> User:
    """Use up a link and return its owner. The caller commits."""
    invalid = APIError("INVALID_LINK", "This link has expired or was already used. Please ask for a new one.", 400)
    stored = session.exec(select(EmailToken).where(
        EmailToken.token_hash == hash_refresh_token(token), EmailToken.purpose == purpose,
    )).first()
    if not stored:
        raise invalid
    user = session.exec(select(User).where(User.user_id == stored.user_id)).first()
    if not user or user.status != UserStatus.ACTIVE or user.email != stored.email:
        raise invalid
    if purpose == P.VERIFY_EMAIL and stored.used_at and user.email_verified:
        return user  # opening the confirmation link twice is not a problem
    # Conditional update, so one link can never be used twice at the same time.
    used = run_update(
        session,
        update(EmailToken)
        .where(EmailToken.id == stored.id, EmailToken.used_at.is_(None), EmailToken.expires_at > utc_now())
        .values(used_at=utc_now())
    )
    if not used:
        raise invalid
    # Either link proves that the owner reads this inbox.
    user.email_verified, user.updated_at = True, utc_now()
    session.add(user)
    if purpose == P.RESET_PASSWORD:
        run_update(session, update(EmailToken).where(
            EmailToken.user_id == user.user_id, EmailToken.purpose == purpose, EmailToken.used_at.is_(None),
        ).values(used_at=utc_now()))
    return user
