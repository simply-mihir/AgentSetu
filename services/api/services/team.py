"""
Who works for a store.

The owner shares a single-use link, so nobody can find out which email addresses
have an account, and it works without an email server. Only the owner changes the
team: otherwise an admin could lock the owner out or appoint more admins.
"""
import logging
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from auth.dependencies import get_merchant_access
from auth.jwt import generate_refresh_token, hash_refresh_token
from config import settings
from database import run_update
from errors import APIError, ErrorCode
from models.merchant import Merchant
from models.merchant_invite import MerchantInvite
from models.merchant_user import MerchantUser, MerchantUserRole
from models.user import User, UserRole
from utils.time import iso_utc, utc_now

logger = logging.getLogger(__name__)
R = MerchantUserRole

LIFETIME = timedelta(days=7)
# What an account needs to be, at least, to use the pages for each role.
ACCOUNT_ROLES = {
    R.OWNER: UserRole.MERCHANT_OWNER, R.ADMIN: UserRole.MERCHANT_ADMIN, R.OPERATOR: UserRole.MERCHANT_OPERATOR,
}
RANK = [UserRole.BUYER, UserRole.MERCHANT_OPERATOR, UserRole.MERCHANT_ADMIN, UserRole.MERCHANT_OWNER]


def _require_owner(session: Session, merchant_id: str, user: User) -> None:
    membership = get_merchant_access(merchant_id, user, session)
    if membership.role != R.OWNER and user.role != UserRole.PLATFORM_ADMIN:
        raise APIError(ErrorCode.FORBIDDEN, "Only the store owner can change the team.", 403)
    if session.exec(select(Merchant.id).where(Merchant.merchant_id == merchant_id)).first() is None:
        raise APIError(ErrorCode.MERCHANT_NOT_FOUND, "Merchant not found.", 404)


def _open_invites(merchant_id: str):
    return select(MerchantInvite).where(
        MerchantInvite.merchant_id == merchant_id, MerchantInvite.used_at.is_(None),
        MerchantInvite.expires_at > utc_now(),
    )


def get_team(session: Session, user: User, merchant_id: str) -> dict:
    """Everyone in the store sees who works there. Email addresses and open links are for managers and the owner."""
    mine = get_merchant_access(merchant_id, user, session)
    is_admin = user.role == UserRole.PLATFORM_ADMIN
    rows = session.exec(
        select(MerchantUser, User).where(MerchantUser.user_id == User.user_id, MerchantUser.merchant_id == merchant_id)
        .order_by(MerchantUser.id)
    ).all()
    can_change = is_admin or mine.role == R.OWNER
    invites = session.exec(_open_invites(merchant_id).order_by(MerchantInvite.id)).all() if can_change else []
    return {
        "can_change": can_change,
        "members": [{
            "user_id": u.user_id,
            "display_name": u.display_name,
            "email": u.email if mine.role != R.OPERATOR or u.user_id == user.user_id else None,
            "role": m.role,
            "joined_at": iso_utc(m.created_at),
            "is_you": u.user_id == user.user_id,
        } for m, u in rows],
        "invites": [{"id": i.id, "role": i.role, "expires_at": iso_utc(i.expires_at)} for i in invites],
    }


def create_invite(session: Session, user: User, merchant_id: str, role: MerchantUserRole) -> dict:
    """The link is shown once. Only its hash is stored."""
    _require_owner(session, merchant_id, user)
    token = generate_refresh_token()
    invite = MerchantInvite(
        token_hash=hash_refresh_token(token), merchant_id=merchant_id, role=role.value,
        created_by=user.user_id, expires_at=utc_now() + LIFETIME,
    )
    session.add(invite)
    session.commit()
    logger.info("Invite %s created for %s by %s", invite.id, merchant_id, user.user_id)
    return {
        "id": invite.id, "role": invite.role, "expires_at": iso_utc(invite.expires_at),
        # After "#", so the browser never sends it to a server, where it would end up in a log.
        "url": f"{settings.effective_frontend_url}/auth/join#token={token}",
    }


def cancel_invite(session: Session, user: User, merchant_id: str, invite_id: int) -> None:
    _require_owner(session, merchant_id, user)
    invite = session.exec(_open_invites(merchant_id).where(MerchantInvite.id == invite_id)).first()
    if not invite:
        raise APIError(ErrorCode.NOT_FOUND, "This link was already used or has expired.", 404)
    session.delete(invite)
    session.commit()


def _find_invite(session: Session, token: str) -> tuple[MerchantInvite, Merchant]:
    row = session.exec(
        select(MerchantInvite, Merchant).where(
            MerchantInvite.token_hash == hash_refresh_token(token), Merchant.merchant_id == MerchantInvite.merchant_id,
            MerchantInvite.used_at.is_(None), MerchantInvite.expires_at > utc_now(),
        )
    ).first()
    if not row:
        raise APIError("INVALID_LINK", "This link has expired or was already used. Ask the store owner for a new one.", 400)
    return row[0], row[1]


def preview_invite(session: Session, token: str) -> dict:
    """What someone is about to join. Holding the link is enough to see it."""
    invite, merchant = _find_invite(session, token)
    return {"merchant_id": merchant.merchant_id, "merchant_name": merchant.name, "role": invite.role}


def join(session: Session, user: User, token: str) -> dict:
    invite, merchant = _find_invite(session, token)
    role = MerchantUserRole(invite.role)
    member = session.exec(select(MerchantUser).where(
        MerchantUser.merchant_id == merchant.merchant_id, MerchantUser.user_id == user.user_id,
    )).first()
    if member:
        raise APIError(ErrorCode.CONFLICT, "You already work for this store.", 409)
    # Conditional update, so one link never lets two people in at the same time.
    used = run_update(
        session,
        update(MerchantInvite).where(MerchantInvite.id == invite.id, MerchantInvite.used_at.is_(None))
        .values(used_at=utc_now())
    )
    if not used:
        raise APIError("INVALID_LINK", "This link was just used. Ask the store owner for a new one.", 400)
    session.add(MerchantUser(merchant_id=merchant.merchant_id, user_id=user.user_id, role=role))
    _raise_account_role(session, user, role)
    try:
        session.commit()
    except IntegrityError:  # joined with another link at the same moment
        session.rollback()
        raise APIError(ErrorCode.CONFLICT, "You already work for this store.", 409) from None
    logger.info("%s joined %s as %s", user.user_id, merchant.merchant_id, role.value)
    return {"merchant_id": merchant.merchant_id, "merchant_name": merchant.name, "role": role, "account_role": user.role}


def _raise_account_role(session: Session, user: User, role: MerchantUserRole) -> None:
    """A buyer's account becomes a merchant account. Never lowers a role."""
    needed = ACCOUNT_ROLES[role]
    if user.role in RANK and RANK.index(user.role) < RANK.index(needed):
        user.role, user.updated_at = needed, utc_now()
        session.add(user)


def _find_member(session: Session, merchant_id: str, user_id: str) -> MerchantUser:
    member = session.exec(select(MerchantUser).where(
        MerchantUser.merchant_id == merchant_id, MerchantUser.user_id == user_id,
    )).first()
    if not member:
        raise APIError(ErrorCode.NOT_FOUND, "This person does not work for the store.", 404)
    if member.role == R.OWNER:
        raise APIError(ErrorCode.FORBIDDEN, "The owner's role cannot be changed.", 403)
    return member


def change_role(session: Session, user: User, merchant_id: str, user_id: str, role: MerchantUserRole) -> None:
    _require_owner(session, merchant_id, user)
    member = _find_member(session, merchant_id, user_id)
    member.role = role
    session.add(member)
    person = session.exec(select(User).where(User.user_id == user_id)).one()
    _raise_account_role(session, person, role)
    session.commit()
    logger.info("%s is now %s of %s, set by %s", user_id, role.value, merchant_id, user.user_id)


def make_owner(session: Session, user: User, merchant_id: str, user_id: str) -> None:
    """Hand the store to someone who works there. The previous owner stays as an admin."""
    _require_owner(session, merchant_id, user)
    _find_member(session, merchant_id, user_id)
    in_store = MerchantUser.merchant_id == merchant_id
    # Conditional updates, so a store never ends up with two owners or none.
    old = run_update(session, update(MerchantUser).where(in_store, MerchantUser.role == R.OWNER).values(role=R.ADMIN))
    new = run_update(session, update(MerchantUser).where(in_store, MerchantUser.user_id == user_id).values(role=R.OWNER))
    still_owner = user.role == UserRole.PLATFORM_ADMIN or old == 1
    if not still_owner or new != 1:
        session.rollback()
        raise APIError(ErrorCode.CONFLICT, "The team changed at the same moment. Reload and try again.", 409)
    person = session.exec(select(User).where(User.user_id == user_id)).one()
    _raise_account_role(session, person, R.OWNER)
    session.commit()
    logger.info("%s now owns %s, set by %s", user_id, merchant_id, user.user_id)


def remove(session: Session, user: User, merchant_id: str, user_id: str) -> None:
    """The owner removes someone, or someone leaves. Access ends with their next request."""
    if user_id != user.user_id:
        _require_owner(session, merchant_id, user)
    session.delete(_find_member(session, merchant_id, user_id))
    session.commit()
    logger.info("%s left %s, removed by %s", user_id, merchant_id, user.user_id)
