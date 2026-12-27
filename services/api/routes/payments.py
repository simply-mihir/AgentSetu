"""
Payment routes: link creation, verification, cancellation and receipts.

The rules live in services/purchase.py and services/settlement.py. This file
adds HTTP concerns only: authentication, rate limits and Idempotency-Key.
"""
import json
import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from auth.dependencies import get_current_user
from config import settings
from database import get_session
from errors import APIError, ErrorCode
from models.idempotency import IdempotencyRecord
from models.user import User
from payments.razorpay_adapter import PaymentStatus
from services import purchase, settlement
from services.access import load_transaction
from utils.rate_limit import limiter
from utils.time import utc_now

router = APIRouter()

PAYMENT_LINK_ENDPOINT = "POST /v1/payments/payment-link"


class CreatePaymentLinkRequest(BaseModel):
    transaction_id: str
    # Buyer limits are loaded server-side from BuyerProfile, never accepted here.


class SimulateRequest(BaseModel):
    outcome: Literal["paid", "failed", "expired"]


def _find_replay(session: Session, user: User, key: str, transaction_id: str) -> JSONResponse | None:
    record = session.exec(
        select(IdempotencyRecord).where(
            IdempotencyRecord.idempotency_key.in_([key, f"{user.user_id}:{key}"]),
            IdempotencyRecord.user_id == user.user_id,
            IdempotencyRecord.endpoint == PAYMENT_LINK_ENDPOINT,
        )
    ).first()
    if not record:
        return None
    if record.expires_at and record.expires_at < utc_now():
        session.delete(record)
        session.commit()
        return None
    body = json.loads(record.response_body)
    if body.get("transaction_id") != transaction_id:
        raise APIError(
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "This Idempotency-Key was already used for a different transaction.", 422,
        )
    return JSONResponse(
        body, record.status_code, headers={"Idempotency-Key": key, "X-Idempotent-Replay": "true"},
    )


@router.post("/payment-link", summary="Create Razorpay Payment Link (after authorization)")
@limiter.limit("10/minute")
def create_payment_link(
    request: Request,
    body: CreatePaymentLinkRequest,
    idempotency_key: str | None = Header(default=None, max_length=200),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """
    Price and stock check → policy → one-time capability → Razorpay.

    Returns `needs_approval: true` instead of a link when the buyer must approve
    first. Repeating the call for the same transaction returns the same link.
    """
    if idempotency_key:
        replay = _find_replay(session, user, idempotency_key, body.transaction_id)
        if replay:
            return replay

    response = purchase.create_payment_link(session, user, body.transaction_id)

    if idempotency_key and response.get("payment_link_id"):
        session.add(IdempotencyRecord(
            # The column is unique across all users, so the key is stored with its owner.
            idempotency_key=f"{user.user_id}:{idempotency_key}",
            endpoint=PAYMENT_LINK_ENDPOINT,
            user_id=user.user_id,
            response_body=json.dumps(response),
            expires_at=utc_now() + timedelta(hours=24),
        ))
        try:
            session.commit()
        except IntegrityError:  # a simultaneous retry stored the same link first
            session.rollback()
    return response


@router.post("/verify/{transaction_id}", summary="Verify payment status (no auto-retry)")
@limiter.limit("30/minute")
def verify_payment(
    request: Request,
    transaction_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Ask Razorpay for the current status. An unpaid link stays open."""
    return settlement.verify_payment(session, user, transaction_id)


@router.post("/cancel/{transaction_id}", summary="Cancel an unpaid order")
def cancel_payment(
    transaction_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return settlement.cancel(session, user, transaction_id)


@router.get("/receipt/{transaction_id}", summary="Get machine-readable commerce receipt")
def get_receipt(
    transaction_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return settlement.build_receipt(session, user, transaction_id)


@router.post("/simulate/{transaction_id}", summary="Demo only: choose the outcome of a simulated payment")
def simulate_payment(
    transaction_id: str,
    body: SimulateRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Exists only in demo mode without Razorpay keys. No money is involved."""
    if not settings.payments_simulated:
        raise APIError(ErrorCode.NOT_FOUND, "Not found.", 404)
    txn = load_transaction(session, user, transaction_id, buyer_action=True, lock=True)
    if not (txn.razorpay_payment_link_id or "").startswith("plink_sim_"):
        raise APIError(ErrorCode.VALIDATION, "This order has no simulated payment link.", 400)
    applied = settlement.apply_payment_status(
        session, txn, PaymentStatus(body.outcome), actor="simulator", amount_inr=txn.amount_inr,
        payment_id=f"pay_sim_{uuid.uuid4().hex[:12]}" if body.outcome != "expired" else None,
        source={"source": "simulator"},
    )
    if not applied:
        raise APIError(ErrorCode.INVALID_STATE, "This payment link is no longer open.", 409)
    session.commit()
    return {"transaction_id": txn.transaction_id, "state": txn.state}
