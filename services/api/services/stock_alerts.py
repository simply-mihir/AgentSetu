"""Emails a store when a product runs low or sells out."""
from sqlmodel import Session, select

from config import settings
from database import one_at_a_time
from models.merchant import Product
from models.stock_alert import DEFAULT_LOW_STOCK, StockAlert
from models.transaction import Transaction
from services import order_email
from services.lines import lines_of


def _find(session: Session, merchant_id: str) -> StockAlert | None:
    return session.exec(select(StockAlert).where(StockAlert.merchant_id == merchant_id)).first()


def low_stock_at(session: Session, merchant_id: str) -> int | None:
    row = _find(session, merchant_id)
    return row.low_stock_at if row else DEFAULT_LOW_STOCK


def set_low_stock_at(session: Session, merchant_id: str, count: int | None) -> None:
    row = _find(session, merchant_id) or StockAlert(merchant_id=merchant_id, low_stock_at=count)
    row.low_stock_at = count
    with one_at_a_time(session):
        session.add(row)
        session.commit()


def after_sale(session: Session, txn: Transaction) -> None:
    """
    Right after the order's products were taken from stock, while they are still
    locked: a product is reported by the one sale that made it low, not by every sale.
    """
    if not settings.email_configured or not txn.merchant_id:
        return
    limit = low_stock_at(session, txn.merchant_id)
    if limit is None:
        return
    low = []
    for line in lines_of(session, txn):
        left = session.exec(select(Product.inventory_count).where(
            Product.merchant_id == txn.merchant_id, Product.product_id == line.product_id)).first()
        if left is not None and left <= limit and (left == 0 or left + line.quantity > limit):
            low.append((line.name, left))
    if low:
        order_email.stock_low(session, txn.merchant_id, low)
