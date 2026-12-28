"""Orders in which the buyer and the store still need each other."""
from sqlmodel import Session, and_, func, or_, select

from models.delivery import Delivery, DeliveryStatus
from models.refund import Refund, RefundStatus
from models.transaction import Transaction
from models.transaction import TransactionState as S

# Conditions for a query on transactions.
FULLY_REFUNDED = select(Refund.transaction_id).where(
    Refund.status == RefundStatus.PROCESSED, Refund.amount_inr >= func.coalesce(Transaction.amount_inr, 0),
    Refund.transaction_id == Transaction.transaction_id,
).exists()
_WAITING_REFUND = select(Refund.transaction_id).where(
    Refund.status.in_((RefundStatus.REQUESTED, RefundStatus.FAILED)),
    Refund.transaction_id == Transaction.transaction_id,
).exists()
_NOT_ARRIVED = select(Delivery.transaction_id).where(
    Delivery.status != DeliveryStatus.DELIVERED, Delivery.transaction_id == Transaction.transaction_id,
).exists()


def open_orders(session: Session, whose) -> str | None:
    """The first order that can still be paid, sent or refunded, and how many more there are."""
    names = session.exec(select(Transaction.product_name).where(
        whose,
        or_(
            Transaction.state.in_((S.PAYMENT_LINK_CREATED, S.PAYMENT_UNKNOWN, S.PAYMENT_SUCCESS)),
            _WAITING_REFUND,
            and_(Transaction.state == S.RECEIPT_ISSUED, _NOT_ARRIVED, ~FULLY_REFUNDED),
        ),
    ).order_by(Transaction.id)).all()
    return names and f"{names[0]}{f' and {len(names) - 1} more' if len(names) > 1 else ''}" or None
