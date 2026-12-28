"""
Runs the built-in demo stores, which have no owner: sends orders, delivers them and
approves refunds a little later, so that a demo buyer sees an order to its end. It uses
the same functions as a person who works for the store.
"""
import logging
import secrets
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from passlib.hash import argon2
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from config import settings
from database import engine
from errors import APIError
from models.delivery import Delivery, DeliveryStatus
from models.merchant import Merchant
from models.merchant_user import MerchantUser, MerchantUserRole
from models.refund import Refund, RefundStatus
from models.transaction import Transaction, TransactionState
from models.user import User, UserRole
from services import delivery, settlement
from services.access import lock_transaction
from utils.background import repeat
from utils.time import utc_now

logger = logging.getLogger(__name__)

EMAIL = "store-staff@demo.invalid"
ACT_AFTER = timedelta(minutes=1)
ARRIVES_AFTER = timedelta(minutes=2)
NOTE = "Approved automatically by this demo store."


def _staff(session: Session, store_ids: list[str]) -> tuple[User, list[str]]:
    """The account that works for these stores, and those of them that nobody else runs."""
    staff = session.exec(select(User).where(User.email == EMAIL)).first()
    if not staff:
        # A random password that is not kept, so nobody can sign in with it.
        staff = User(email=EMAIL, display_name="Demo Staff", role=UserRole.MERCHANT_OWNER, hashed_password=argon2.hash(secrets.token_urlsafe(32)))
        session.add(staff)
        session.flush()
    members = session.exec(select(MerchantUser).where(col(MerchantUser.merchant_id).in_(store_ids))).all()
    taken = {m.merchant_id for m in members if m.user_id != staff.user_id}
    known = {m.merchant_id for m in members if m.user_id == staff.user_id}
    existing = session.exec(select(Merchant.merchant_id).where(col(Merchant.merchant_id).in_(store_ids))).all()
    for merchant_id in set(existing) - taken - known:
        session.add(MerchantUser(merchant_id=merchant_id, user_id=staff.user_id, role=MerchantUserRole.OWNER))
    session.commit()
    return staff, [merchant_id for merchant_id in existing if merchant_id not in taken]


def run_stores(session: Session, store_ids: list[str], now: datetime | None = None) -> int:
    """Returns how many orders moved on."""
    now = now or utc_now()
    try:
        staff, stores = _staff(session, store_ids)
    except IntegrityError:  # another worker was first
        session.rollback()
        return 0
    paid = select(Delivery.transaction_id).join(Transaction, Transaction.transaction_id == Delivery.transaction_id).where(  # type: ignore[arg-type]
        Transaction.state == TransactionState.RECEIPT_ISSUED, col(Transaction.merchant_id).in_(stores))
    to_send = session.exec(paid.where(Delivery.status == DeliveryStatus.PENDING, Transaction.updated_at < now - ACT_AFTER)).all()
    arriving = session.exec(paid.where(Delivery.status == DeliveryStatus.SHIPPED, col(Delivery.shipped_at) < now - ARRIVES_AFTER)).all()
    refunds = session.exec(select(Refund.refund_id).where(
        Refund.status == RefundStatus.REQUESTED, col(Refund.merchant_id).in_(stores), Refund.updated_at < now - ACT_AFTER)).all()
    session.commit()

    def send(transaction_id: str) -> None:
        lock_transaction(session, Transaction.transaction_id == transaction_id)
        found = delivery.find_delivery(session, transaction_id)
        if found and found.status == DeliveryStatus.PENDING:  # another worker may have been faster
            delivery.ship(session, staff, transaction_id, delivery.Shipment(
                carrier="Demo Courier", tracking_number=f"DEMO{transaction_id[-6:].upper()}"))

    jobs: list[tuple[Callable[[str], object], str]] = [(send, each) for each in to_send]
    jobs += [(lambda each: delivery.confirm_delivered(session, staff, each), each) for each in arriving]
    jobs += [(lambda each: settlement.decide_refund(session, staff, each, True, NOTE), each) for each in refunds]
    moved = 0
    for job, each in jobs:
        try:
            job(each)
            moved += 1
        except APIError as e:  # for example refunded before it was sent
            logger.info("Demo staff could not handle %s: %s", each, e.code)
        session.rollback()  # ends what a refused step left open
    return moved


def start_demo_staff(store_ids: list[str]) -> threading.Event | None:
    if not settings.is_demo or settings.razorpay_is_live:
        return None

    def work(run: int) -> None:
        with Session(engine) as session:
            run_stores(session, store_ids)

    return repeat("demo-staff", work, minutes=0.5, first_wait=20)
