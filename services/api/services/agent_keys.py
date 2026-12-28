"""Agent keys: creating, checking and revoking them, and what a key may reach."""
import hashlib
import secrets
from datetime import timedelta

from sqlmodel import Session, or_, select, update

from database import run_update
from errors import APIError, ErrorCode
from models.agent_key import AgentKey, AgentOrder
from models.transaction import Transaction
from models.user import User, UserRole, UserStatus
from utils.time import iso_utc, utc_now

PREFIX = "ask_"
MAX_KEYS = 20


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def key_dict(key: AgentKey) -> dict:
    return {
        "key_id": key.key_id, "name": key.name, "last_four": key.last_four,
        "max_order_inr": key.max_order_inr, "daily_limit_inr": key.daily_limit_inr, "can_approve": key.can_approve,
        "created_at": iso_utc(key.created_at), "last_used_at": iso_utc(key.last_used_at),
    }


def active_keys(session: Session, user: User) -> list[AgentKey]:
    return list(session.exec(
        select(AgentKey).where(AgentKey.user_id == user.user_id, AgentKey.revoked_at.is_(None)).order_by(AgentKey.id)
    ).all())


def create_key(
    session: Session, user: User, name: str, max_order_inr: int, daily_limit_inr: int, can_approve: bool,
) -> dict:
    if user.role == UserRole.PLATFORM_ADMIN:
        raise APIError(ErrorCode.FORBIDDEN, "Platform administrators cannot give agents access.", 403)
    if len(active_keys(session, user)) >= MAX_KEYS:
        raise APIError("TOO_MANY_KEYS", f"You can have {MAX_KEYS} agent keys. Revoke one you no longer use.", 409)
    raw = PREFIX + secrets.token_urlsafe(32)
    key = AgentKey(user_id=user.user_id, name=name, key_hash=_hash(raw), last_four=raw[-4:],
                   max_order_inr=max_order_inr, daily_limit_inr=daily_limit_inr, can_approve=can_approve)
    session.add(key)
    session.commit()
    return {**key_dict(key), "key": raw}


def revoke_key(session: Session, user: User, key_id: str) -> None:
    changed = run_update(session, update(AgentKey).where(
        AgentKey.key_id == key_id, AgentKey.user_id == user.user_id, AgentKey.revoked_at.is_(None),
    ).values(revoked_at=utc_now()))
    if not changed:
        raise APIError(ErrorCode.NOT_FOUND, "Agent key not found.", 404)
    session.commit()


def revoke_all(session: Session, user_id: str) -> None:
    """The caller commits."""
    run_update(session, update(AgentKey).where(
        AgentKey.user_id == user_id, AgentKey.revoked_at.is_(None)).values(revoked_at=utc_now()))


def find_caller(session: Session, raw: str) -> tuple[User, AgentKey] | None:
    """The key and its owner, if both may still be used."""
    found = session.exec(
        select(AgentKey, User).join(User, User.user_id == AgentKey.user_id)
        .where(AgentKey.key_hash == _hash(raw), AgentKey.revoked_at.is_(None), User.status == UserStatus.ACTIVE)
    ).first()
    if not found:
        return None
    key, user = found
    now = utc_now()
    a_minute_ago = now - timedelta(minutes=1)  # precise enough, and spares a write on every call
    if key.last_used_at is None or key.last_used_at < a_minute_ago:
        run_update(session, update(AgentKey).where(AgentKey.id == key.id).values(last_used_at=now))
        session.commit()
    return user, key


# ── What a key may reach ────────────────────────────────────────────────────

def own_orders(key: AgentKey):
    return select(AgentOrder.transaction_id).where(AgentOrder.key_id == key.key_id)


def require_own_order(session: Session, key: AgentKey, reference: str) -> None:
    """`reference` is a transaction or correlation ID. Someone else's order looks like a missing one."""
    found = session.exec(select(Transaction.id).where(
        or_(Transaction.transaction_id == reference, Transaction.correlation_id == reference),
        Transaction.transaction_id.in_(own_orders(key)), Transaction.buyer_id == key.user_id,
    )).first()
    if not found:
        raise APIError(ErrorCode.NOT_FOUND, "This agent key has no such order.", 404)


def names_for(session: Session, transaction_ids: list[str]) -> dict[str, str]:
    """The agent that started each order."""
    return dict(session.exec(
        select(AgentOrder.transaction_id, AgentKey.name).join(AgentKey, AgentKey.key_id == AgentOrder.key_id)
        .where(AgentOrder.transaction_id.in_(transaction_ids))
    ).all())

