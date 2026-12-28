"""
Closing a store for good.

Orders, invoices and payouts stay, because buyers and the tax office may still ask for
them. The catalog, the bank account and everyone's access go. Later refund requests
are decided by the platform.
"""
import logging
import re
from datetime import timedelta

from sqlalchemy import delete
from sqlmodel import Session, col, func, select, update

from database import one_at_a_time, run_update
from errors import APIError, ErrorCode
from models.charges import DiscountCode, StoreCharges
from models.closed_store import ClosedStore
from models.delivery import Delivery
from models.image import Image
from models.merchant import Merchant, Product
from models.merchant_invite import MerchantInvite
from models.merchant_user import MerchantUser
from models.order_line import BasketItem
from models.payout import PayoutAccount
from models.product_option import ProductOption
from models.review import WishlistItem
from models.stock_alert import StockAlert
from models.tax import ProductTax
from models.transaction import Transaction
from models.user import User
from services import order_email, payouts
from services.open_orders import FULLY_REFUNDED, open_orders
from utils.time import to_ist, utc_now

logger = logging.getLogger(__name__)


def require_not_closed(session: Session, merchant_id: str) -> None:
    if session.exec(select(ClosedStore.id).where(ClosedStore.merchant_id == merchant_id)).first():
        raise APIError(ErrorCode.INVALID_STATE, "This store was closed for good.", 409)


def problems(session: Session, merchant_id: str) -> list[str]:
    """Why the store cannot be closed yet."""
    found = []
    if names := open_orders(session, Transaction.merchant_id == merchant_id):
        found.append(f"There are open orders: {names}. Unpaid ones have to be paid or cancelled first. Mark paid ones as delivered, and decide about refunds.")
    if until := _returns_until(session, merchant_id):
        found.append(f"Buyers can still return products until {to_ist(until):%d %B %Y}.")
    money = payouts.balance(session, merchant_id)
    if payouts._pending(session, merchant_id):
        found.append("A payout to you is on its way.")
    elif (owed := money["waiting_inr"] + money["available_inr"]) > 0:
        found.append(f"₹{owed} still has to be paid out to you.")
    elif owed < 0:
        found.append(f"₹{-owed} was refunded after it was paid out to you. Please contact support to settle it.")
    return found


def _returns_until(session: Session, merchant_id: str):
    """The longest return period in the catalog, counted from the last arrival."""
    policies = session.exec(select(Product.return_policy).where(Product.merchant_id == merchant_id).distinct()).all()
    days = max((int(match.group(1)) for policy in policies if (match := re.match(r"(\d{1,4})[_ -]?days?", policy))), default=0)
    last = session.exec(
        select(func.max(Delivery.delivered_at)).join(Transaction, Transaction.transaction_id == Delivery.transaction_id)
        .where(Transaction.merchant_id == merchant_id, ~FULLY_REFUNDED)
    ).one()
    until = last and last + timedelta(days=days)
    return until if until and until > utc_now() else None


def close(session: Session, user: User, merchant_id: str) -> None:
    """The caller has checked that this is the owner, and the password. Either everything happens or nothing."""
    # Changing the store first locks it, so an order that is being paid for at the same
    # moment either is seen by the checks below, or finds the store closed.
    run_update(session, update(Merchant).where(Merchant.merchant_id == merchant_id).values(
        is_active=False, description="", logo_url="", arm_json=None, refund_authority="human_only", updated_at=utc_now()))
    payouts._lock(session, merchant_id)
    try:
        require_not_closed(session, merchant_id)
        if found := problems(session, merchant_id):
            raise APIError("STORE_IN_USE", " ".join(found), 409, {"problems": found})
    except APIError:
        session.rollback()
        raise
    order_email.store_closed(session, merchant_id)
    for table in (Product, ProductOption, ProductTax, Image, StockAlert, StoreCharges, DiscountCode, BasketItem, WishlistItem,
                  PayoutAccount, MerchantInvite, MerchantUser):
        run_update(session, delete(table).where(col(table.merchant_id) == merchant_id))
    session.add(ClosedStore(merchant_id=merchant_id, closed_by=user.user_id))
    with one_at_a_time(session):
        session.commit()
    logger.info("Store %s closed by %s", merchant_id, user.user_id)
