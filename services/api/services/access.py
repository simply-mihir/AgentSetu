"""Who may see or act on a transaction. The single source for REST and MCP."""
from sqlmodel import Session, select, update

from database import run_update
from errors import APIError, ErrorCode
from models.merchant_user import MerchantUser
from models.transaction import Transaction
from models.user import User, UserRole


def merchant_ids_for(session: Session, user: User) -> list[str]:
    return list(session.exec(
        select(MerchantUser.merchant_id).where(MerchantUser.user_id == user.user_id)
    ).all())


def lock_transaction(session: Session, condition) -> Transaction | None:
    """
    Fetch one transaction and serialize concurrent changes to it until the caller
    commits. For trusted callers: it does not check who is asking.
    """
    hold(session, condition)
    return session.exec(select(Transaction).where(condition).execution_options(populate_existing=True)).first()


def hold(session: Session, condition) -> None:
    """An UPDATE takes a row lock on PostgreSQL and the write lock on SQLite,
    where SELECT ... FOR UPDATE does nothing. The value is left unchanged."""
    run_update(
        session,
        update(Transaction).where(condition).values(updated_at=Transaction.updated_at)
        .execution_options(synchronize_session=False)
    )


def load_transaction(
    session: Session,
    user: User,
    transaction_id: str,
    *,
    buyer_action: bool = False,
    lock: bool = False,
) -> Transaction:
    """
    Fetch a transaction the user may access, or raise 404/403.

    buyer_action: only the buyer (or a platform admin) may do this. A merchant can
        see an order but must never select, approve or pay on the buyer's behalf.
    lock: serialize concurrent changes to this transaction until the caller commits.
    """
    condition = Transaction.transaction_id == transaction_id
    if lock:
        txn = lock_transaction(session, condition)
    else:
        txn = session.exec(select(Transaction).where(condition).execution_options(populate_existing=True)).first()
    if not txn:
        raise APIError(ErrorCode.NOT_FOUND, "Transaction not found.", 404)

    if user.role == UserRole.PLATFORM_ADMIN or txn.buyer_id == user.user_id:
        return txn
    if buyer_action:
        if txn.buyer_id is None:  # legacy anonymous transaction: the first buyer claims it
            txn.buyer_id = user.user_id
            session.add(txn)
            return txn
    elif txn.merchant_id and user.role != UserRole.BUYER and txn.merchant_id in merchant_ids_for(session, user):
        return txn
    raise APIError(ErrorCode.FORBIDDEN, "Not authorized for this transaction.", 403)
