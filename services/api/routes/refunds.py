"""Refund routes. Buyers request, merchants decide (unless policy allows agents to)."""
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, func, or_, select

from auth.dependencies import get_current_user
from database import get_session
from models.refund import Refund
from models.transaction import Transaction
from models.user import User, UserRole
from services import settlement
from services.access import merchant_ids_for
from utils.numbers import MAX_NUMBER

router = APIRouter()


class RefundRequest(BaseModel):
    transaction_id: str
    reason: str = Field(default="", max_length=500)
    amount_inr: int | None = Field(default=None, gt=0, description="Leave out to ask for everything that was paid")


class RefundDecision(BaseModel):
    note: str = Field(default="", max_length=500)


class RefundApproval(RefundDecision):
    amount_inr: int | None = Field(default=None, gt=0, description="Leave out to pay what the buyer asked for")


@router.post("/", summary="Request a refund for a paid order, in full or in part")
def request_refund(
    body: RefundRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return settlement.request_refund(session, user, body.transaction_id, body.reason, body.amount_inr)


@router.get("/", summary="List refunds for your orders or your stores")
def list_refunds(
    response: Response,
    status: list[str] | None = Query(None, max_length=10, description="Repeat it to ask for several"),
    merchant_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=MAX_NUMBER),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Newest first. The total number of matches is in the `X-Total-Count` header."""
    query = select(Refund, Transaction).where(Refund.transaction_id == Transaction.transaction_id)
    if user.role != UserRole.PLATFORM_ADMIN:
        query = query.where(or_(
            Refund.buyer_id == user.user_id, Refund.merchant_id.in_(merchant_ids_for(session, user)),
        ))
    if status:
        query = query.where(Refund.status.in_([s.upper() for s in status]))
    if merchant_id:
        query = query.where(Refund.merchant_id == merchant_id)
    total = session.exec(select(func.count()).select_from(query.subquery())).one()
    response.headers["X-Total-Count"] = str(total)
    query = query.order_by(Refund.created_at.desc(), Refund.id.desc()).offset(offset).limit(limit)
    return {"refunds": [
        {**settlement.refund_dict(r), "product_name": t.product_name, "merchant_name": t.merchant_name,
         "order_amount_inr": t.amount_inr}
        for r, t in session.exec(query).all()
    ]}


@router.post("/{refund_id}/approve", summary="Merchant pays a refund, in full or in part")
def approve_refund(
    refund_id: str,
    body: RefundApproval,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return settlement.decide_refund(session, user, refund_id, accept=True, note=body.note, amount_inr=body.amount_inr)


@router.post("/{refund_id}/reject", summary="Merchant declines a refund")
def reject_refund(
    refund_id: str,
    body: RefundDecision,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return settlement.decide_refund(session, user, refund_id, accept=False, note=body.note)
