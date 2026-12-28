"""
What each store is owed, and the transfers that settle it.

With simulated or test payments, transfers are automatic and simulated as well. With
real money this only keeps the books: a person at the platform makes the bank transfer
and then enters its reference here.
"""
import logging
import secrets
import threading
from collections.abc import Iterable
from datetime import timedelta

from sqlmodel import Session, and_, case, col, func, or_, select, update

from config import settings
from database import engine, one_at_a_time, run_update
from errors import APIError, ErrorCode
from models.delivery import Delivery
from models.merchant import Merchant
from models.payout import OrderFee, Payout, PayoutAccount, PayoutStatus
from models.refund import Refund, RefundStatus
from models.transaction import Transaction, TransactionState
from models.user import User
from services import order_email
from utils.background import repeat
from utils.crypto import decrypt, encrypt
from utils.time import iso_utc, utc_now

logger = logging.getLogger(__name__)

PAID = (TransactionState.PAYMENT_SUCCESS, TransactionState.RECEIPT_ISSUED)


def record_fee(session: Session, txn: Transaction) -> None:
    """Fix the platform's share of an order that was just paid. The caller commits."""
    if rate_bp := round(settings.platform_fee_percent * 100):
        session.add(OrderFee(transaction_id=txn.transaction_id, rate_bp=rate_bp))


def after_fee(amount_inr: int) -> int:
    """What is left of an order for the store, at today's rate."""
    return amount_inr - (amount_inr * round(settings.platform_fee_percent * 100) + 5000) // 10000


def balances(session: Session, merchant_ids: Iterable[str] | None = None) -> dict[str, dict[str, int]]:
    """
    Per store: `waiting_inr` is sold but not payable yet, `available_inr` can be paid
    out now. The latter is below zero if an order was refunded after its payout; the
    next sales make up for it. The platform's fee is off both, and `fees_inr` adds it up.
    """
    refunded = case((Refund.status == RefundStatus.PROCESSED, Refund.amount_inr), else_=0)
    kept = func.coalesce(Transaction.amount_inr, 0) - refunded
    fee = (kept * func.coalesce(OrderFee.rate_bp, 0) + 5000) // 10000  # to the nearest rupee, per order
    net = kept - fee
    cutoff = utc_now() - timedelta(days=settings.payout_hold_days)
    payable = and_(
        # The store sent it a while ago. Orders from before deliveries were recorded count from their creation.
        or_(col(Delivery.shipped_at) <= cutoff, and_(Delivery.id.is_(None), Transaction.created_at <= cutoff)),
        or_(Refund.id.is_(None), Refund.status.in_((RefundStatus.PROCESSED, RefundStatus.REJECTED))),
    )
    sales = select(Transaction.merchant_id, func.sum(net), func.sum(case((payable, net), else_=0)), func.sum(fee)) \
        .outerjoin(OrderFee, OrderFee.transaction_id == Transaction.transaction_id) \
        .outerjoin(Refund, Refund.transaction_id == Transaction.transaction_id) \
        .outerjoin(Delivery, Delivery.transaction_id == Transaction.transaction_id) \
        .where(Transaction.state.in_(PAID)).group_by(Transaction.merchant_id)
    payouts = select(Payout.merchant_id, func.sum(Payout.amount_inr)) \
        .where(Payout.status != PayoutStatus.CANCELLED).group_by(Payout.merchant_id)
    if merchant_ids is not None:
        wanted = list(merchant_ids)
        sales = sales.where(Transaction.merchant_id.in_(wanted))
        payouts = payouts.where(Payout.merchant_id.in_(wanted))
    settled = {merchant_id: int(amount) for merchant_id, amount in session.exec(payouts).all()}
    result = {
        merchant_id: {"waiting_inr": int(total - ready), "available_inr": int(ready) - settled.pop(merchant_id, 0), "fees_inr": int(fees)}
        for merchant_id, total, ready, fees in session.exec(sales).all() if merchant_id
    }
    return result | {merchant_id: {"waiting_inr": 0, "available_inr": -amount, "fees_inr": 0} for merchant_id, amount in settled.items()}


def balance(session: Session, merchant_id: str) -> dict[str, int]:
    return balances(session, [merchant_id]).get(merchant_id, {"waiting_inr": 0, "available_inr": 0, "fees_inr": 0})


def payout_dict(payout: Payout) -> dict:
    return {
        "payout_id": payout.payout_id, "merchant_id": payout.merchant_id, "amount_inr": payout.amount_inr,
        "status": payout.status, "destination": payout.destination, "reference": payout.reference,
        "created_at": iso_utc(payout.created_at), "settled_at": iso_utc(payout.settled_at),
    }


def _account(session: Session, merchant_id: str) -> PayoutAccount | None:
    return session.exec(select(PayoutAccount).where(PayoutAccount.merchant_id == merchant_id)
                        .execution_options(populate_existing=True)).first()


def _lock(session: Session, merchant_id: str) -> PayoutAccount | None:
    """One change at a time to a store's bank account and payouts, until the caller commits."""
    run_update(session, update(PayoutAccount).where(PayoutAccount.merchant_id == merchant_id)
               .values(updated_at=PayoutAccount.updated_at).execution_options(synchronize_session=False))
    return _account(session, merchant_id)


def _new_payout(account: PayoutAccount, amount: int, created_by: str) -> Payout:
    return Payout(merchant_id=account.merchant_id, amount_inr=amount, created_by=created_by,
                  destination=f"{account.holder_name}, {account.ifsc}, account ending {account.last4}")


def _pending(session: Session, merchant_id: str) -> Payout | None:
    return session.exec(select(Payout).where(Payout.merchant_id == merchant_id, Payout.status == PayoutStatus.PENDING)).first()


def store_overview(session: Session, merchant_id: str) -> dict:
    """For the store. Even its owner sees only the end of the account number."""
    account = _account(session, merchant_id)
    payouts = session.exec(select(Payout).where(Payout.merchant_id == merchant_id).order_by(Payout.id.desc()).limit(100)).all()
    return {
        **balance(session, merchant_id), "hold_days": settings.payout_hold_days,
        "fee_percent": settings.platform_fee_percent, "automatic": settings.payouts_automatic,
        "account": account and {"holder_name": account.holder_name, "ifsc": account.ifsc, "last4": account.last4,
                                "updated_at": iso_utc(account.updated_at)},
        "payouts": [payout_dict(p) for p in payouts],
    }


def save_account(session: Session, user: User, merchant_id: str, holder_name: str, ifsc: str, number: str) -> None:
    account = _lock(session, merchant_id)
    if _pending(session, merchant_id):
        raise APIError(ErrorCode.CONFLICT, "A payout to the current account is on its way. Try again when it has arrived.", 409)
    account = account or PayoutAccount(merchant_id=merchant_id, holder_name="", ifsc="", account_encrypted="", last4="", updated_by="")
    account.holder_name, account.ifsc = holder_name, ifsc
    account.account_encrypted, account.last4 = encrypt(number), number[-4:]
    account.updated_by, account.updated_at = user.user_id, utc_now()
    session.add(account)
    order_email.payout_account_changed(session, merchant_id, account.last4)
    with one_at_a_time(session):
        session.commit()
    if settings.payouts_automatic:
        pay_automatically(session, merchant_id)


# ── Automatic, with test money ──────────────────────────────────────────────

def pay_automatically(session: Session, merchant_id: str) -> Payout | None:
    """Pay a store what it can get now, through a simulated bank. None if there is nothing to pay."""
    account = _lock(session, merchant_id)
    amount = balance(session, merchant_id)["available_inr"]
    if not account or amount <= 0 or _pending(session, merchant_id):
        session.rollback()
        return None
    payout = _new_payout(account, amount, "agentsetu")
    payout.status, payout.settled_at, payout.reference = PayoutStatus.PAID, utc_now(), f"SIM{secrets.token_hex(5).upper()}"
    session.add(payout)
    order_email.payout_sent(session, payout)
    session.commit()
    return payout


def pay_everyone(session: Session) -> int:
    """Returns how many stores were paid."""
    ready = [merchant_id for merchant_id, amounts in balances(session).items() if amounts["available_inr"] > 0]
    with_account = session.exec(select(PayoutAccount.merchant_id).where(col(PayoutAccount.merchant_id).in_(ready))).all()
    session.rollback()
    paid = sum(pay_automatically(session, merchant_id) is not None for merchant_id in with_account)
    if paid:
        logger.info("Paid %s stores (simulated)", paid)
    return paid


def start_automatic_payouts() -> threading.Event | None:
    if not settings.payouts_automatic:
        return None

    def pay(run: int) -> None:
        with Session(engine) as session:
            pay_everyone(session)

    return repeat("automatic-payouts", pay, minutes=5, first_wait=15)


# ── For the platform ────────────────────────────────────────────────────────

def platform_overview(session: Session) -> list[dict]:
    """Every store with money in it or a payout on its way. Those that can be paid come first."""
    amounts = balances(session)
    pending = {p.merchant_id: p for p in session.exec(select(Payout).where(Payout.status == PayoutStatus.PENDING)).all()}
    accounts = {a.merchant_id: a for a in session.exec(select(PayoutAccount)).all()}
    stores = []
    for merchant in session.exec(select(Merchant).where(Merchant.merchant_id.in_(list(amounts)))).all():
        amount, payout, account = amounts[merchant.merchant_id], pending.get(merchant.merchant_id), accounts.get(merchant.merchant_id)
        if not payout and not any(amount.values()):
            continue
        stores.append({
            "merchant_id": merchant.merchant_id, "name": merchant.name, **amount, "has_account": account is not None,
            # The full number is shown only while someone has to make a transfer to it.
            "pending": payout and {
                **payout_dict(payout), "holder_name": account.holder_name if account else "", "ifsc": account.ifsc if account else "",
                "account_number": decrypt(account.account_encrypted) if account else None,
            },
        })
    return sorted(stores, key=lambda s: (s["pending"] is None, not s["has_account"], -s["available_inr"], s["name"]))


def start(session: Session, user: User, merchant_id: str) -> dict:
    """Reserve everything a store can get now."""
    account = _lock(session, merchant_id)
    if not account:
        raise APIError(ErrorCode.INVALID_STATE, "This store has not given a bank account yet.", 409)
    if decrypt(account.account_encrypted) is None:
        raise APIError(ErrorCode.INVALID_STATE, "The bank account cannot be read, because the encryption key changed. "
                       "The store has to enter it again.", 409)
    if _pending(session, merchant_id):
        raise APIError(ErrorCode.CONFLICT, "A payout to this store is already on its way.", 409)
    amount = balance(session, merchant_id)["available_inr"]
    if amount <= 0:
        raise APIError(ErrorCode.INVALID_STATE, "There is nothing to pay out to this store now.", 409)
    payout = _new_payout(account, amount, user.user_id)
    session.add(payout)
    with one_at_a_time(session):
        session.commit()
    return payout_dict(payout)


def settle(session: Session, payout_id: str, status: str, reference: str = "") -> dict:
    """The transfer was made (`PAID`, with the bank's reference), or it was not (`CANCELLED`)."""
    changed = run_update(session, update(Payout).where(Payout.payout_id == payout_id, Payout.status == PayoutStatus.PENDING)
                         .values(status=status, reference=reference, settled_at=utc_now()))
    payout = session.exec(select(Payout).where(Payout.payout_id == payout_id).execution_options(populate_existing=True)).first()
    if not payout:
        raise APIError(ErrorCode.NOT_FOUND, "Payout not found.", 404)
    if not changed:
        raise APIError(ErrorCode.INVALID_STATE, f"This payout is already {payout.status.lower()}.", 409)
    if status == PayoutStatus.PAID:
        order_email.payout_sent(session, payout)
    session.commit()
    return payout_dict(payout)
