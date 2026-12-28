"""
Deleting an account.

Stores must keep their sales records, so orders, refunds and the audit trail stay,
without anything that says who the buyer was. The user row stays too, because those
records point to it, but it holds no personal data and nobody can sign in with it.
"""
import json
import logging
import uuid

from sqlalchemy import delete
from sqlmodel import Session, and_, func, or_, select, update

from database import run_update
from errors import APIError, ErrorCode
from models.agent_key import AgentKey, AgentOrder
from models.audit import AuditEvent
from models.delivery import Delivery, DeliveryStatus
from models.email_token import EmailToken
from models.idempotency import IdempotencyRecord
from models.merchant import Merchant
from models.merchant_user import MerchantUser, MerchantUserRole
from models.order_line import BasketItem
from models.refresh_token import RefreshToken
from models.refund import Refund, RefundStatus
from models.review import Review, WishlistItem
from models.transaction import Transaction
from models.transaction import TransactionState as S
from models.two_step import RecoveryCode, TwoStep
from models.user import BuyerProfile, User, UserRole, UserStatus
from services import tax
from services.lines import quantity_of
from services.mailer import queue_email
from utils.time import utc_now

logger = logging.getLogger(__name__)

DELETED_NAME = "Deleted user"


def delete_account(session: Session, user: User, unknown_password: str) -> None:
    """
    The caller has checked the password. Either everything happens or nothing.
    `unknown_password` is the hash of a password that nobody knows.
    """
    if user.role == UserRole.PLATFORM_ADMIN:
        raise APIError(ErrorCode.FORBIDDEN, "Platform administrators cannot delete their own account.", 403)
    user_id = user.user_id
    # Changing the rows first locks them, so a purchase made at the same moment either
    # is seen by the checks below, or finds a limit of ₹0. Orders come before the
    # profile, the order in which a purchase locks them.
    own_orders = select(Transaction.transaction_id).where(Transaction.buyer_id == user_id)
    run_update(session, update(Transaction).where(Transaction.buyer_id == user_id)
               .values(buyer_intent="", updated_at=Transaction.updated_at))
    run_update(session, update(BuyerProfile).where(BuyerProfile.user_id == user_id).values(
        daily_limit_inr=0, per_transaction_auto_limit_inr=0, approval_threshold_inr=0,
        blocked_categories="[]", blocked_merchants="[]", updated_at=utc_now(),
    ))
    run_update(session, delete(MerchantUser).where(
        MerchantUser.user_id == user_id, MerchantUser.role != MerchantUserRole.OWNER))
    try:
        _require_no_store(session, user_id)
        _require_nothing_open(session, user_id)
    except APIError:
        session.rollback()
        raise

    # Whatever the buyer typed is also in the search words, the audit trail and the refund.
    for txn in session.exec(select(Transaction).where(Transaction.buyer_id == user_id)).all():
        run_update(session, update(Transaction).where(Transaction.id == txn.id).values(
            parsed_constraints=json.dumps({"selected_quantity": quantity_of(txn)}), candidates_json="[]",
            selected_reason="", updated_at=Transaction.updated_at,
        ))
    own_events = AuditEvent.transaction_id.in_(own_orders)
    run_update(session, update(AuditEvent).where(
        own_events, AuditEvent.event_type.in_(("intent.received", "catalog.discovered", "delivery.shipped")),
    ).values(input_summary=json.dumps({"deleted": True})))
    reasons = select(Refund.reason).where(Refund.buyer_id == user_id)
    run_update(session, update(AuditEvent).where(
        own_events, or_(AuditEvent.event_type == "refund.requested", AuditEvent.result.in_(reasons)),
    ).values(result=None))
    run_update(session, update(Delivery).where(Delivery.buyer_id == user_id).values(
        recipient_name=DELETED_NAME, phone="", line1="", line2="", city="", state="", postal_code="",
        tracking_number="", tracking_url="",  # a carrier's page may show the address
    ))
    run_update(session, update(Refund).where(Refund.buyer_id == user_id).values(reason=""))
    run_update(session, update(Review).where(Review.user_id == user_id).values(comment=""))  # the stars still count
    tax.forget_recipients(session, own_orders, DELETED_NAME)
    own_keys = select(AgentKey.key_id).where(AgentKey.user_id == user_id)
    run_update(session, delete(AgentOrder).where(AgentOrder.key_id.in_(own_keys)))
    for table in (AgentKey, BasketItem, WishlistItem, RefreshToken, EmailToken, TwoStep, RecoveryCode, IdempotencyRecord):
        run_update(session, delete(table).where(table.user_id == user_id))

    queue_email(session, user.email, "Your AgentSetu account was deleted", [
        f"Hi {user.display_name},",
        "Your account and your personal data were deleted. This is the last email we send you.",
        "Stores keep their sales records, without your name or address.",
    ])
    user.email = f"{user_id}-{uuid.uuid4().hex[:8]}@deleted.invalid"
    user.display_name, user.hashed_password = DELETED_NAME, unknown_password
    user.status, user.email_verified, user.updated_at = UserStatus.SUSPENDED, False, utc_now()
    session.add(user)
    session.commit()
    logger.info("Account %s deleted", user_id)


def _require_no_store(session: Session, user_id: str) -> None:
    store = session.exec(
        select(Merchant.name).join(MerchantUser, MerchantUser.merchant_id == Merchant.merchant_id)
        .where(MerchantUser.user_id == user_id)
    ).first()
    if store:
        raise APIError(
            "OWNS_STORE", f"You own {store}. Make someone else its owner on the Team page first, so its buyers can still be helped.", 409,
        )


def _require_nothing_open(session: Session, user_id: str) -> None:
    """Money or a parcel is still on its way, so the store or the buyer still needs the other."""
    refunded = select(Refund.transaction_id).where(
        Refund.status == RefundStatus.PROCESSED, Refund.amount_inr >= func.coalesce(Transaction.amount_inr, 0),
        Refund.transaction_id == Transaction.transaction_id,
    ).exists()
    waiting_refund = select(Refund.transaction_id).where(
        Refund.status.in_((RefundStatus.REQUESTED, RefundStatus.FAILED)),
        Refund.transaction_id == Transaction.transaction_id,
    ).exists()
    not_arrived = select(Delivery.transaction_id).where(
        Delivery.status != DeliveryStatus.DELIVERED, Delivery.transaction_id == Transaction.transaction_id,
    ).exists()
    names = session.exec(select(Transaction.product_name).where(
        Transaction.buyer_id == user_id,
        or_(
            Transaction.state.in_((S.PAYMENT_LINK_CREATED, S.PAYMENT_UNKNOWN, S.PAYMENT_SUCCESS)),
            waiting_refund,
            and_(Transaction.state == S.RECEIPT_ISSUED, not_arrived, ~refunded),
        ),
    ).order_by(Transaction.id)).all()
    if names:
        more = f" and {len(names) - 1} more" if len(names) > 1 else ""
        raise APIError(
            "OPEN_ORDERS",
            f"You still have an open order: {names[0]}{more}. Cancel unpaid orders, confirm the ones that arrived, "
            "and wait for refunds. Then try again.", 409,
        )
