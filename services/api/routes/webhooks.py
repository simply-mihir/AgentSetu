"""
Razorpay webhook handler.
Security: HMAC-SHA256 signature verified BEFORE any state mutation.
Idempotency: provider event ID stored; duplicate events are safely skipped.
"""
import hashlib
import json
import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from database import get_session, run_update
from errors import APIError, ErrorCode
from models.transaction import Transaction
from models.webhook import WebhookEvent
from payments.razorpay_adapter import PaymentStatus, razorpay_adapter
from services import settlement
from utils.time import utc_now

logger = logging.getLogger(__name__)
router = APIRouter()

# A worker that dies mid-event leaves it RECEIVED. After this long, a redelivery may take over.
STALE_AFTER = timedelta(minutes=5)


async def _raw_body(request: Request) -> bytes:
    return await request.body()


@router.post("/razorpay", summary="Razorpay webhook endpoint")
def razorpay_webhook(request: Request, body: bytes = Depends(_raw_body), session: Session = Depends(get_session)):
    signature = request.headers.get("X-Razorpay-Signature", "")
    if not razorpay_adapter.verify_webhook_signature(body, signature):
        logger.warning("Webhook signature validation FAILED — request rejected")
        _record_invalid_attempt(session, body)
        raise APIError(ErrorCode.WEBHOOK_INVALID, "Invalid webhook signature.", 400)

    try:
        payload = json.loads(body)
        event_type = str(payload.get("event", "unknown"))
        entities = {name: (part or {}).get("entity") or {} for name, part in (payload.get("payload") or {}).items()}
    except (ValueError, AttributeError):
        raise APIError(ErrorCode.VALIDATION, "Invalid JSON payload.", 400) from None

    event_id = (
        request.headers.get("X-Razorpay-Event-Id")
        or payload.get("id") or payload.get("event_id")
        or hashlib.sha256(body).hexdigest()[:32]
    )
    event, duplicate = _claim_event(session, str(event_id), event_type, body)
    if duplicate:
        logger.info("Webhook duplicate skipped: %s", event_id)
        return {"received": True, "duplicate": True, "webhook_id": event.webhook_id}

    webhook_id = event.webhook_id
    try:
        result = _process(session, event, event_type, entities)
        session.commit()
        return {"received": True, "webhook_id": webhook_id, **result}
    except Exception as e:
        # Mark it FAILED and return a 500, so Razorpay redelivers and we try again.
        session.rollback()
        logger.exception("Webhook %s failed", event_id)
        run_update(
        session,
        update(WebhookEvent).where(WebhookEvent.webhook_id == webhook_id)
            .values(processing_status="FAILED", error_message=type(e).__name__, processed_at=utc_now())
        )
        session.commit()
        raise


def _claim_event(session: Session, event_id: str, event_type: str, body: bytes) -> tuple[WebhookEvent, bool]:
    """Take ownership of an event. The second value is True if someone else has it."""
    event = WebhookEvent(
        provider="razorpay", provider_event_id=event_id, event_type=event_type,
        payload_hash=hashlib.sha256(body).hexdigest(), signature_valid=True, processing_status="RECEIVED",
    )
    session.add(event)
    try:
        session.commit()
        return event, False
    except IntegrityError:
        session.rollback()

    now = utc_now()
    mine = WebhookEvent.provider == "razorpay", WebhookEvent.provider_event_id == event_id
    # Conditional update: of several simultaneous redeliveries, exactly one matches.
    claimed = run_update(
        session,
        update(WebhookEvent)
        .where(*mine, (WebhookEvent.processing_status == "FAILED") | (
            (WebhookEvent.processing_status == "RECEIVED") & (WebhookEvent.received_at < now - STALE_AFTER)
        ))
        .values(processing_status="RECEIVED", received_at=now, error_message=None, processed_at=None)
    )
    session.commit()
    return session.exec(select(WebhookEvent).where(*mine)).one(), claimed == 0


def _process(session: Session, event: WebhookEvent, event_type: str, entities: dict) -> dict:
    def finish(status: str, error: str | None = None):
        event.processing_status, event.error_message, event.processed_at = status, error, utc_now()
        session.add(event)

    if event_type.startswith("refund."):
        matched = event_type not in ("refund.processed", "refund.failed") or settlement.apply_refund_webhook(
            session, entities.get("refund", {}).get("id", ""), event_type == "refund.processed",
        )
        finish("PROCESSED" if matched else "FAILED", None if matched else "refund_not_found")
        return {"matched": matched}

    link, payment = entities.get("payment_link", {}), entities.get("payment", {})
    entity = link or payment
    txn = _find_transaction(session, link, payment)
    if not txn:
        logger.warning("Webhook: no transaction for %s", entity.get("id"))
        finish("FAILED", "transaction_not_found")
        return {"matched": False}

    event.transaction_id, event.payment_link_id = txn.transaction_id, link.get("id")
    status = razorpay_adapter.map_rzp_status(entity.get("status", "unknown"))
    if status in (PaymentStatus.UNKNOWN, PaymentStatus.CREATED, PaymentStatus.PENDING):
        # Nothing has been settled, so there is nothing to change.
        finish("PROCESSED")
        return {"matched": True, "new_state": txn.state}

    paise = link.get("amount_paid") or payment.get("amount")
    applied = settlement.apply_payment_status(
        session, txn, status, actor="razorpay",
        amount_inr=paise // 100 if status == PaymentStatus.PAID and isinstance(paise, int) else None,
        payment_id=payment.get("id"),
        source={"webhook_event": event_type},
    )
    if not applied:
        finish("PROCESSED", f"ignored_in_state:{txn.state.value}")
        return {"matched": True, "skipped": True, "reason": "illegal_transition"}
    finish("PROCESSED")
    logger.info("Webhook processed: txn=%s state=%s", txn.transaction_id, txn.state.value)
    return {"matched": True, "new_state": txn.state}


def _find_transaction(session: Session, link: dict, payment: dict) -> Transaction | None:
    """Match by our own reference first, then by link ID. Returns the row locked."""
    candidates = []
    for entity in (link, payment):
        notes = entity.get("notes")  # Razorpay sends [] when there are none
        candidates.append(notes.get("transaction_id") if isinstance(notes, dict) else None)
        candidates.append(str(entity.get("reference_id") or "").split("-")[0])
    for transaction_id in filter(None, candidates):
        txn = _lock(session, Transaction.transaction_id == transaction_id)
        if txn:
            return txn
    return _lock(session, Transaction.razorpay_payment_link_id == link["id"]) if link.get("id") else None


def _lock(session: Session, condition) -> Transaction | None:
    run_update(
        session,
        update(Transaction).where(condition).values(updated_at=Transaction.updated_at)
        .execution_options(synchronize_session=False)
    )
    return session.exec(select(Transaction).where(condition).execution_options(populate_existing=True)).first()


def _record_invalid_attempt(session: Session, body: bytes) -> None:
    """Keep a trace of forged or misconfigured calls. One row per distinct body."""
    digest = hashlib.sha256(body).hexdigest()
    session.add(WebhookEvent(
        provider="razorpay", provider_event_id=f"INVALID:{digest[:32]}", event_type="unknown",
        payload_hash=digest, signature_valid=False, processing_status="INVALID_SIGNATURE",
    ))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
