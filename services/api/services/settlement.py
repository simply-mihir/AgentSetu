"""
What happens after a payment link exists: settling, cancelling, receipts, refunds.

Webhooks, manual verification and the demo simulator all report through
`apply_payment_status`, so a payment has the same effect however we learn of it.
"""
import hashlib
import json
import logging
import re
from datetime import timedelta

from sqlmodel import Session, select, update

from audit import seals
from audit.service import audit_service
from auth.dependencies import assert_merchant_owner_or_admin
from capability.service import capability_service
from database import run_update
from errors import APIError, ErrorCode
from models.audit import AuditEvent
from models.delivery import DeliveryStatus
from models.merchant import Merchant, Product
from models.refund import Refund, RefundStatus
from models.transaction import Transaction, TransactionState
from models.user import User
from payments.razorpay_adapter import PaymentStatus, razorpay_adapter
from services import order_email, payouts, stock_alerts, tax
from services.access import load_transaction, lock_transaction
from services.charges import charge_dict, charges_of
from services.delivery import delivery_for, find_delivery
from services.lines import lines_of, written
from services.purchase import UNPAID_STATES, load_json
from utils.time import iso_utc, utc_now

logger = logging.getLogger(__name__)
S = TransactionState

MESSAGE_UNKNOWN = (
    "The payment status is uncertain. Nothing has been retried. "
    "Check again in a few minutes before paying a second time."
)
MESSAGE_CLOSED = "The payment link closed before it was paid. You have not been charged and can order again."
REASON_CLOSED = "The payment arrived after the order was closed."
NOTE_REFUND_FAILED = "The payment provider could not process the refund."
MESSAGE_AMOUNT = "The amount paid does not match this order. Contact support with the transaction ID."


# ── Payment status ──────────────────────────────────────────────────────────

def apply_payment_status(
    session: Session,
    txn: Transaction,
    status: PaymentStatus,
    *,
    actor: str,
    amount_inr: int | None = None,
    payment_id: str | None = None,
    source: dict | None = None,
) -> bool:
    """
    Move a transaction to match what the provider reports. The caller locks the
    row and commits. Returns False if the report cannot apply to this state.
    """
    def record(event_type: str, result: str, next_state: str | None = None, by: str = actor):
        audit_service.record(
            session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id, actor=by,
            event_type=event_type, payment_reference=payment_id or txn.razorpay_payment_link_id,
            input_summary={**(source or {}), "provider_status": status.value},
            result=result, next_state=next_state, flush_only=True,
        )

    if txn.state not in (S.PAYMENT_LINK_CREATED, S.PAYMENT_UNKNOWN):
        if status == PaymentStatus.PAID and txn.state not in (S.PAYMENT_SUCCESS, S.RECEIPT_ISSUED):
            if session.exec(select(Refund.id).where(Refund.transaction_id == txn.transaction_id)).first() is None:
                logger.error("Payment received for %s order %s", S(txn.state).value, txn.transaction_id)
                record("payment.unexpected", "paid_after_order_closed")
                _ask_store_to_refund(session, txn, amount_inr, payment_id)
        return False

    session.add(txn)

    if status == PaymentStatus.PAID:
        txn.razorpay_payment_id = payment_id or txn.razorpay_payment_id
        if amount_inr is not None and txn.amount_inr is not None and amount_inr != txn.amount_inr:
            if txn.recovery_action == MESSAGE_AMOUNT:
                return False  # known already, and only a person can resolve it
            logger.error("Amount mismatch on %s: paid %s, expected %s", txn.transaction_id, amount_inr, txn.amount_inr)
            txn.state, txn.recovery_action = S.PAYMENT_UNKNOWN, MESSAGE_AMOUNT
            record("payment.amount_mismatch", f"paid_{amount_inr}_expected_{txn.amount_inr}", "PAYMENT_UNKNOWN")
            return True
        txn.failure_reason = txn.recovery_action = None
        record("payment.status", "payment_captured", "PAYMENT_SUCCESS")
        txn.state = S.RECEIPT_ISSUED
        record("receipt.issued", "receipt_generated", "RECEIPT_ISSUED", by="agentsetu")
        in_stock = _change_stock(session, txn, -1)
        if not in_stock:
            record("stock.short", "sold_more_than_in_stock", by="agentsetu")
        payouts.record_fee(session, txn)
        tax.issue_invoice(session, txn)
        order_email.order_paid(session, txn, written(lines_of(session, txn)), in_stock)
        stock_alerts.after_sale(session, txn)
    elif status in (PaymentStatus.CANCELLED, PaymentStatus.EXPIRED):
        record("payment.status", f"payment_link_{status.value}", "PAYMENT_FAILED")
        txn.state = S.RECOVERY_PROPOSED
        txn.failure_reason = f"payment_link_{status.value}"
        txn.recovery_action = MESSAGE_CLOSED
        record("recovery.proposed", "order_again", "RECOVERY_PROPOSED", by="agentsetu")
    elif status == PaymentStatus.FAILED:
        # One failed attempt. The link is still live and the buyer can try again on it.
        record("payment.attempt_failed", "link_still_open")
    elif status == PaymentStatus.UNKNOWN and txn.state != S.PAYMENT_UNKNOWN:
        txn.state, txn.recovery_action = S.PAYMENT_UNKNOWN, MESSAGE_UNKNOWN
        record("payment.status", "status_unknown", "PAYMENT_UNKNOWN")
    elif status == PaymentStatus.CREATED and txn.recovery_action == MESSAGE_UNKNOWN:
        # The provider answers again: nothing was paid, so the buyer can pay or cancel as before.
        txn.state, txn.recovery_action = S.PAYMENT_LINK_CREATED, None
        record("payment.status", "link_still_open", "PAYMENT_LINK_CREATED")
    return True


def _ask_store_to_refund(session: Session, txn: Transaction, amount_inr: int | None, payment_id: str | None) -> None:
    """Money arrived for a closed order. Nothing will be sent for it, so the store finds a refund to decide."""
    amount = amount_inr or txn.amount_inr
    if not (txn.merchant_id and txn.buyer_id and amount):
        return
    txn.razorpay_payment_id = payment_id or txn.razorpay_payment_id
    refund = Refund(transaction_id=txn.transaction_id, merchant_id=txn.merchant_id, buyer_id=txn.buyer_id,
                    amount_inr=amount, reason=REASON_CLOSED)
    session.add_all([txn, refund])
    session.flush()
    _record_refund(session, txn, refund, "agentsetu", "refund.requested")
    order_email.paid_after_closing(session, txn, refund)


def _change_stock(session: Session, txn: Transaction, direction: int) -> bool:
    """
    Take the order's products from stock (-1) or put them back (1). False if the
    store had fewer than were sold, or a product is gone; that one is then at zero.
    """
    complete = True
    # Always in the same sequence, so two orders with the same products cannot wait for each other.
    for line in sorted(lines_of(session, txn), key=lambda line: line.product_id):
        by = direction * line.quantity
        product = update(Product).where(Product.merchant_id == txn.merchant_id, Product.product_id == line.product_id)
        # Computed in SQL so simultaneous sales cannot overwrite each other.
        changed = run_update(session, product.where(Product.inventory_count + by >= 0).values(
            inventory_count=Product.inventory_count + by).execution_options(synchronize_session=False))
        if not changed:
            complete = False
            run_update(session, product.values(inventory_count=0).execution_options(synchronize_session=False))
    return complete


def _stock_was_returned(session: Session, txn: Transaction, refund: Refund) -> bool:
    """True if this refund, once paid, means that the items never leave the store."""
    delivery = find_delivery(session, txn.transaction_id)
    short = select(AuditEvent.id).where(
        AuditEvent.transaction_id == txn.transaction_id, AuditEvent.event_type == "stock.short",
    )
    return (
        txn.state == S.RECEIPT_ISSUED
        and refund.amount_inr >= (txn.amount_inr or 0)
        and (delivery is None or delivery.status == DeliveryStatus.PENDING)
        and session.exec(short).first() is None  # items the store never had cannot come back
    )


def verify_payment(session: Session, user: User, transaction_id: str) -> dict:
    """Ask the provider for the current status. Never retries or charges anything."""
    txn = load_transaction(session, user, transaction_id)
    if not txn.razorpay_payment_link_id:
        raise APIError(ErrorCode.VALIDATION, "This order has no payment link yet.", 400)

    link = razorpay_adapter.fetch_payment_link(txn.razorpay_payment_link_id)
    txn = load_transaction(session, user, transaction_id, lock=True)
    apply_payment_status(
        session, txn, link.status, actor="agentsetu", amount_inr=link.amount_inr,
        payment_id=link.payment_id, source={"source": "verify"},
    )
    session.commit()
    return {
        "transaction_id": txn.transaction_id,
        "state": txn.state,
        "razorpay_status": link.status,
        "payment_link_url": txn.razorpay_payment_link_url,
        "recovery_message": txn.recovery_action,
        "receipt_available": txn.state == S.RECEIPT_ISSUED,
    }


def cancel(session: Session, user: User, transaction_id: str) -> dict:
    """Cancel an unpaid order. A live link must be closed at the provider first."""
    txn = load_transaction(session, user, transaction_id, lock=True)
    if txn.state not in (*UNPAID_STATES, S.PAYMENT_LINK_CREATED):
        raise APIError(
            ErrorCode.INVALID_STATE,
            f"Cannot cancel: this order is {S(txn.state).value.replace('_', ' ').lower()}.",
            400, {"state": S(txn.state).value},
        )

    link_cancelled = False
    if txn.state == S.PAYMENT_LINK_CREATED and txn.razorpay_payment_link_id:
        link_cancelled = razorpay_adapter.cancel_payment_link(txn.razorpay_payment_link_id)
        if not link_cancelled:
            link = razorpay_adapter.fetch_payment_link(txn.razorpay_payment_link_id)
            if link.status == PaymentStatus.PAID:
                apply_payment_status(
                    session, txn, link.status, actor="agentsetu", amount_inr=link.amount_inr,
                    payment_id=link.payment_id, source={"source": "cancel"},
                )
                session.commit()
                raise APIError(ErrorCode.ALREADY_PAID, "This order has already been paid. Request a refund instead.", 409)
            if link.status not in (PaymentStatus.CANCELLED, PaymentStatus.EXPIRED):
                raise APIError(
                    ErrorCode.CANCEL_FAILED,
                    "The payment provider could not cancel the link, so it can still be paid. Please try again.", 502,
                )

    txn.state, txn.failure_reason = S.CANCELLED, "cancelled_by_user"
    session.add(txn)
    capability_service.revoke_for_transaction(session, txn.transaction_id, reason="user_cancelled", commit=False)
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id, actor=user.user_id,
        event_type="payment.cancelled", input_summary={"razorpay_cancelled": link_cancelled},
        result="cancelled_by_user", next_state="CANCELLED", flush_only=True,
    )
    session.commit()
    return {"transaction_id": txn.transaction_id, "state": txn.state, "razorpay_cancelled": link_cancelled}


# ── Receipt ─────────────────────────────────────────────────────────────────

def build_receipt(session: Session, user: User, transaction_id: str) -> dict:
    """A self-contained record of the order. `receipt_hash` covers the `receipt` object."""
    txn = load_transaction(session, user, transaction_id)
    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == txn.merchant_id)).first()
    lines, products = lines_of(session, txn), _products_of(session, txn)
    events = session.exec(
        select(AuditEvent).where(AuditEvent.transaction_id == transaction_id)
        .order_by(AuditEvent.timestamp, AuditEvent.id)
    ).all()

    receipt = {
        "receipt_version": "1.0",
        "schema": "agentsetu-receipt-v1",
        "transaction_id": txn.transaction_id,
        "correlation_id": txn.correlation_id,
        "fingerprint": txn.fingerprint,
        "buyer": {"buyer_id": txn.buyer_id},
        "merchant": {
            "merchant_id": txn.merchant_id,
            "name": txn.merchant_name,
            "category": merchant.category if merchant else None,
        },
        "line_items": [{
            "product_id": line.product_id,
            "name": line.name,
            "category": product.category if product else None,
            "quantity": line.quantity,
            "unit_price_inr": line.unit_price_inr,  # what was paid, not today's catalog price
            "delivery_sla_days": [product.delivery_sla_days_min, product.delivery_sla_days_max] if product else None,
            "return_policy": product.return_policy if product else None,
        } for line in lines for product in [products.get(line.product_id)]],
        "charges": charge_dict(charges_of(session, txn)),
        "total_amount_inr": txn.amount_inr,
        "currency": merchant.currency if merchant else "INR",
        "intent": {
            "raw": txn.buyer_intent[:500] if txn.buyer_intent else None,
            "parsed_constraints": load_json(txn.parsed_constraints, {}),
        },
        "policy": {"decision": txn.policy_result, "reason_codes": load_json(txn.policy_reason_codes, [])},
        "approval": {
            "approval_id": txn.approval_id,
            "approved_by": txn.approved_by,
            "approved_at": iso_utc(txn.approved_at),
        },
        "payment": {
            "provider": "razorpay",
            "payment_link_id": txn.razorpay_payment_link_id,
            "payment_link_url": txn.razorpay_payment_link_url,
            "payment_id": txn.razorpay_payment_id,
            "order_id": txn.razorpay_order_id,
        },
        "state": txn.state.value,
        "failure_reason": txn.failure_reason,
        "recovery_action": txn.recovery_action,
        "created_at": iso_utc(txn.created_at),
        "updated_at": iso_utc(txn.updated_at),
        "audit_event_count": len(events),
    }
    refund = session.exec(select(Refund).where(Refund.transaction_id == transaction_id)).first()
    return {
        "receipt": receipt,
        "receipt_hash": hashlib.sha256(json.dumps(receipt, sort_keys=True, default=str).encode()).hexdigest(),
        "refund": refund_dict(refund) if refund else None,
        "delivery": delivery_for(session, user, txn),
        "tax_documents": tax.documents_of(session, transaction_id),
        "integrity": seals.check(session, transaction_id),
        "audit_trail": [{
            "event_id": e.event_id,
            "event_type": e.event_type,
            "actor": e.actor,
            "timestamp": iso_utc(e.timestamp),
            "decision": e.decision,
            "reason_codes": load_json(e.reason_codes, []),
            "result": e.result,
            "next_state": e.next_state,
        } for e in events],
    }


# ── Refunds ─────────────────────────────────────────────────────────────────

def refund_dict(r: Refund) -> dict:
    return {
        "refund_id": r.refund_id,
        "transaction_id": r.transaction_id,
        "merchant_id": r.merchant_id,
        "amount_inr": r.amount_inr,
        "reason": r.reason,
        "status": r.status,
        "provider_refund_id": r.provider_refund_id,
        "decision_note": r.decision_note,
        "created_at": iso_utc(r.created_at),
        "updated_at": iso_utc(r.updated_at),
    }


def _products_of(session: Session, txn: Transaction) -> dict[str, Product]:
    """The order's products as they are in the catalog now, without deleted ones."""
    ids = [line.product_id for line in lines_of(session, txn)]
    return {p.product_id: p for p in session.exec(
        select(Product).where(Product.merchant_id == txn.merchant_id, Product.product_id.in_(ids))
    ).all()}


def _within_return_window(session: Session, txn: Transaction) -> bool:
    """
    True if the policy ("7_days") of every product still covers the order. The days
    count from the arrival, or the latest promised one if nobody confirmed it.
    """
    products = _products_of(session, txn)
    if len(products) < len(lines_of(session, txn)):
        return False
    policies = [re.match(r"(\d+)[_ -]?days?", p.return_policy) for p in products.values()]
    if not policies or not all(policies):
        return False
    delivery = find_delivery(session, txn.transaction_id)
    if delivery and delivery.status == DeliveryStatus.PENDING:
        return True  # not even sent
    slowest = max(p.delivery_sla_days_max for p in products.values())
    start = delivery and (delivery.delivered_at or (
        delivery.shipped_at and delivery.shipped_at + timedelta(days=slowest)))
    if not start:  # an order from before deliveries were recorded
        start = session.exec(
            select(AuditEvent.timestamp)
            .where(AuditEvent.transaction_id == txn.transaction_id, AuditEvent.event_type == "receipt.issued")
        ).first() or txn.created_at
    return utc_now() <= start + timedelta(days=min(int(p.group(1)) for p in policies if p))


def _record_refund(session: Session, txn: Transaction, refund: Refund, actor: str, event_type: str) -> None:
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id, actor=actor,
        event_type=event_type, decision=refund.status, payment_reference=refund.provider_refund_id,
        input_summary={"refund_id": refund.refund_id, "amount_inr": refund.amount_inr},
        result=refund.decision_note or refund.reason or None, flush_only=True,
    )
    # Whoever is asking or deciding right now sees a failure on the page.
    if event_type not in ("refund.requested", "refund.failed"):
        order_email.refund_changed(session, txn, refund, event_type)


def _pay_refund(session: Session, txn: Transaction, refund: Refund, decided_by: str) -> None:
    """Send the refund to the provider. The transaction row must be locked."""
    refund.decided_by, refund.updated_at = decided_by, utc_now()
    payment_id = txn.razorpay_payment_id
    if not payment_id and txn.razorpay_payment_link_id:
        payment_id = txn.razorpay_payment_id = razorpay_adapter.fetch_payment_link(txn.razorpay_payment_link_id).payment_id
    result = razorpay_adapter.refund_payment(payment_id, refund.amount_inr, refund.refund_id)
    refund.status = RefundStatus.PROCESSED if result.success else RefundStatus.FAILED
    refund.provider_refund_id = result.refund_id
    refund.amount_inr = result.amount_inr or refund.amount_inr
    if not result.success:
        logger.error("Refund %s failed: %s", refund.refund_id, result.error)
        refund.decision_note = NOTE_REFUND_FAILED
    else:
        if _stock_was_returned(session, txn, refund):
            _change_stock(session, txn, 1)
        tax.issue_credit_note(session, txn, refund)
    session.add_all([txn, refund])
    _record_refund(session, txn, refund, decided_by, "refund.processed" if result.success else "refund.failed")


def request_refund(
    session: Session, user: User, transaction_id: str, reason: str, amount_inr: int | None = None,
) -> dict:
    """
    Buyer asks for all of the money back, or for `amount_inr` of it. It is paid at once if the merchant allows agent
    refunds and the return window is open; otherwise the merchant decides.
    """
    txn = load_transaction(session, user, transaction_id, buyer_action=True, lock=True)
    if txn.state != S.RECEIPT_ISSUED or not (txn.merchant_id and txn.amount_inr and txn.buyer_id):
        raise APIError(ErrorCode.REFUND_NOT_ALLOWED, "Only a paid order can be refunded.", 400)
    amount = _refund_amount(amount_inr, limit=txn.amount_inr)

    refund = session.exec(select(Refund).where(Refund.transaction_id == transaction_id)).first()
    if refund and refund.status != RefundStatus.FAILED:
        raise APIError(
            ErrorCode.REFUND_EXISTS, f"A refund for this order is already {refund.status.lower()}.",
            409, {"refund_id": refund.refund_id, "status": refund.status},
        )
    if refund is None:
        refund = Refund(
            transaction_id=txn.transaction_id, merchant_id=txn.merchant_id,
            buyer_id=txn.buyer_id, amount_inr=amount,
        )
    refund.amount_inr = amount
    refund.reason, refund.status, refund.decision_note = reason.strip(), RefundStatus.REQUESTED, ""
    refund.updated_at = utc_now()
    session.add(refund)
    session.flush()
    _record_refund(session, txn, refund, user.user_id, "refund.requested")

    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == txn.merchant_id)).one()
    if merchant.refund_authority == "agent_allowed" and _within_return_window(session, txn):
        _pay_refund(session, txn, refund, decided_by="policy")
    if refund.status != RefundStatus.PROCESSED:  # paid at once: there is nothing left to decide
        order_email.refund_changed(session, txn, refund, "refund.requested")
    session.commit()
    return refund_dict(refund)


def _refund_amount(amount_inr: int | None, limit: int) -> int:
    if amount_inr is not None and amount_inr > limit:
        raise APIError(ErrorCode.VALIDATION, f"You can refund at most ₹{limit}.", 400, {"max_amount_inr": limit})
    return amount_inr or limit


def decide_refund(
    session: Session, user: User, refund_id: str, accept: bool, note: str = "", amount_inr: int | None = None,
) -> dict:
    """Merchant owner or admin approves a waiting refund, or a smaller `amount_inr` of it, or rejects it."""
    refund = session.exec(select(Refund).where(Refund.refund_id == refund_id)).first()
    if not refund:
        raise APIError(ErrorCode.NOT_FOUND, "Refund not found.", 404)
    assert_merchant_owner_or_admin(refund.merchant_id, user, session)

    # Locking the order makes a double click pay once.
    txn = load_transaction(session, user, refund.transaction_id, lock=True)
    session.refresh(refund)
    if refund.status not in (RefundStatus.REQUESTED, RefundStatus.FAILED):
        raise APIError(ErrorCode.REFUND_EXISTS, f"This refund is already {refund.status.lower()}.", 409,
                       {"status": refund.status})
    if accept:
        refund.amount_inr = _refund_amount(amount_inr, limit=refund.amount_inr)
    refund.decision_note = note.strip()
    if accept:
        _pay_refund(session, txn, refund, decided_by=user.user_id)
    else:
        refund.status, refund.decided_by, refund.updated_at = RefundStatus.REJECTED, user.user_id, utc_now()
        session.add(refund)
        _record_refund(session, txn, refund, user.user_id, "refund.rejected")
    session.commit()
    if refund.status == RefundStatus.FAILED:
        raise APIError(ErrorCode.REFUND_FAILED, "The payment provider could not process the refund. Please try again.", 502)
    return refund_dict(refund)


def apply_refund_webhook(session: Session, entity: dict, processed: bool) -> bool:
    """Match by our own reference first: if the provider's answer got lost, its refund ID is unknown here."""
    notes = entity.get("notes")  # Razorpay sends [] when there are none
    ours, theirs = notes.get("refund_id") if isinstance(notes, dict) else None, entity.get("id")
    refund = None
    if ours:
        refund = session.exec(select(Refund).where(Refund.refund_id == str(ours))).first()
    if not refund and theirs:
        refund = session.exec(select(Refund).where(Refund.provider_refund_id == str(theirs))).first()
    if not refund:
        return False
    # Wait for an approval that is being saved at this moment, then look again.
    txn = lock_transaction(session, Transaction.transaction_id == refund.transaction_id)
    session.refresh(refund)
    if not txn or (theirs and refund.provider_refund_id not in (None, str(theirs))):
        return bool(txn)  # news about an earlier attempt
    status = RefundStatus.PROCESSED if processed else RefundStatus.FAILED
    if refund.status != status:
        if refund.status == RefundStatus.PROCESSED and _stock_was_returned(session, txn, refund):
            _change_stock(session, txn, -1)  # the refund did not work after all, so the order stands
        refund.status, refund.updated_at = status, utc_now()
        refund.provider_refund_id = str(theirs) if theirs else refund.provider_refund_id
        if processed:
            refund.decision_note = "" if refund.decision_note == NOTE_REFUND_FAILED else refund.decision_note
            if isinstance(entity.get("amount"), int):
                refund.amount_inr = entity["amount"] // 100
            if _stock_was_returned(session, txn, refund):
                _change_stock(session, txn, 1)
            tax.issue_credit_note(session, txn, refund)
        else:
            tax.cancel_credit_note(session, txn.transaction_id)
        session.add(refund)
        _record_refund(session, txn, refund, "razorpay", "refund.processed" if processed else "refund.failed")
        if not processed:  # it was accepted before, so nobody would notice
            order_email.refund_changed(session, txn, refund, "refund.failed")
    return True
