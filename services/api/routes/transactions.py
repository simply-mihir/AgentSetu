"""
Transaction routes: buyer intent → discovery → selection → policy → approval.

All endpoints require authentication. Buyers see their own transactions, merchant
users also see their merchants' orders, PLATFORM_ADMIN sees everything.
"""
import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, func, or_, select

from auth.dependencies import get_current_user
from database import get_session
from models.delivery import Delivery
from models.order_line import OrderLine
from models.refund import Refund
from models.transaction import Transaction, TransactionState
from models.user import User, UserRole
from services import agent_keys, purchase
from services.access import load_transaction, merchant_ids_for
from services.charges import charge_dict, charges_of
from services.delivery import delivery_for
from services.lines import OrderRequest, line_dicts, lines_for, lines_of, written
from services.settlement import refund_dict
from utils.numbers import MAX_NUMBER
from utils.rate_limit import limiter

router = APIRouter()

Scope = Literal["purchases", "sales"]
MAX_EXPORT = 50_000  # rows; about 10 MB


class IntentRequest(BaseModel):
    message: str = Field(max_length=10_000)  # the parser reads the first 2,000 characters
    session_id: str | None = None


class SelectProductRequest(BaseModel):
    transaction_id: str
    product_id: str
    merchant_id: str
    quantity: int | None = Field(default=None, ge=1, le=100)
    discount_code: str | None = Field(default=None, max_length=40)


class TransactionRequest(BaseModel):
    transaction_id: str


class EvaluatePolicyRequest(BaseModel):
    merchant_id: str
    product_id: str
    amount_inr: int
    quantity: int = Field(default=1, ge=1, le=100)
    is_approved: bool = False


@router.post("/intent", summary="Process buyer intent — discover + rank products")
@limiter.limit("20/minute")
def process_intent(
    request: Request,
    body: IntentRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return purchase.start_intent(session, user, body.message)


@router.post("/", summary="Order one or more known products of a store, without a search")
def create_order(
    body: OrderRequest, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return purchase.start_order(session, user, body.merchant_id, [(i.product_id, i.quantity) for i in body.items],
                                discount_code=body.discount_code)


@router.post("/select", summary="Select a product (repeatable until a payment link exists)")
def select_product(
    body: SelectProductRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return purchase.select_product(
        session, user, body.transaction_id, body.merchant_id, body.product_id, body.quantity, body.discount_code,
    )


@router.post("/policy/evaluate", summary="Preview the policy decision for a purchase")
def evaluate_policy(
    body: EvaluatePolicyRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return purchase.preview_policy(session, user, **body.model_dump())


@router.post("/approve", summary="Buyer approves a pending transaction")
def approve_transaction(
    body: TransactionRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return purchase.approve(session, user, body.transaction_id)


@router.post("/{transaction_id}/reorder", summary="Start a new order for the same products")
def reorder(
    transaction_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return purchase.buy_again(session, user, transaction_id)


def _agent_names(session: Session, user: User, txns: list[Transaction]) -> dict[str, str]:
    """Which agent started each order. Only the buyer sees that."""
    return agent_keys.names_for(session, [t.transaction_id for t in txns if t.buyer_id == user.user_id])


def _visible_transactions(
    session: Session, user: User, scope: Scope | None,
    state: TransactionState | None, merchant_id: str | None, q: str | None,
):
    """Filters shared by the list and the CSV export."""
    query = select(Transaction)
    if user.role == UserRole.PLATFORM_ADMIN and scope is None:
        pass
    elif scope == "purchases" or (scope is None and user.role == UserRole.BUYER):
        query = query.where(Transaction.buyer_id == user.user_id)
    else:
        query = query.where(Transaction.merchant_id.in_(merchant_ids_for(session, user)))
    if state:
        query = query.where(Transaction.state == state)
    if merchant_id:
        query = query.where(Transaction.merchant_id == merchant_id)
    if q:
        query = query.where(or_(*(
            func.lower(column).contains(q.lower(), autoescape=True)
            for column in (Transaction.product_name, Transaction.merchant_name,
                           Transaction.buyer_intent, Transaction.transaction_id)
        )))
    return query


@router.get("/export.csv", summary="Download transactions as CSV")
def export_transactions(
    scope: Scope | None = None,
    state: TransactionState | None = None,
    merchant_id: str | None = None,
    q: str | None = Query(None, max_length=100),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    query = _visible_transactions(session, user, scope, state, merchant_id, q)
    columns = ["transaction_id", "created_at", "state", "merchant_name", "product_name", "quantity", "items", "amount_inr",
               "refund_status", "refund_amount_inr", "delivery_status"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    rows = session.exec(
        select(Transaction, Refund.status, Refund.amount_inr, Delivery.status)
        .outerjoin(Refund, Refund.transaction_id == Transaction.transaction_id)
        .outerjoin(Delivery, Delivery.transaction_id == Transaction.transaction_id)
        .where(Transaction.id.in_(query.with_only_columns(Transaction.id)))
        .order_by(Transaction.created_at.desc(), Transaction.id.desc()).limit(MAX_EXPORT)
    )
    lines: dict[str, list[OrderLine]] = {}
    for line in session.exec(select(OrderLine).where(
        OrderLine.transaction_id.in_(query.with_only_columns(Transaction.transaction_id))).order_by(OrderLine.id)):
        lines.setdefault(line.transaction_id, []).append(line)
    for txn, refund_status, refund_amount, delivery_status in rows:
        row = {**purchase.transaction_summary(txn), "state": txn.state.value, "items": "; ".join(written(lines.get(txn.transaction_id, []))),
               "refund_status": refund_status,
               "refund_amount_inr": refund_amount, "delivery_status": delivery_status}
        # A leading quote stops spreadsheets from running merchant text as a formula.
        writer.writerow([
            f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v
            for v in (row[c] for c in columns)
        ])
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="agentsetu-transactions.csv"',
    })


@router.get("/{transaction_id}", summary="Get transaction details")
def get_transaction(
    transaction_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    txn = load_transaction(session, user, transaction_id)
    refund = session.exec(select(Refund).where(Refund.transaction_id == transaction_id)).first()
    return {**purchase.transaction_detail(txn), "items": line_dicts(lines_of(session, txn)),
            "charges": charge_dict(charges_of(session, txn)), "refund": refund_dict(refund) if refund else None,
            "delivery": delivery_for(session, user, txn), "agent_name": _agent_names(session, user, [txn]).get(transaction_id)}


@router.get("/", summary="List transactions, newest first")
def list_transactions(
    response: Response,
    scope: Scope | None = None,
    state: TransactionState | None = None,
    merchant_id: str | None = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=MAX_NUMBER),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """The total number of matches is in the `X-Total-Count` header."""
    query = _visible_transactions(session, user, scope, state, merchant_id, q)
    total = session.exec(select(func.count()).select_from(query.subquery())).one()
    response.headers["X-Total-Count"] = str(total)
    txns = session.exec(
        query.order_by(Transaction.created_at.desc(), Transaction.id.desc()).offset(offset).limit(limit)
    ).all()
    refunds, deliveries = (
        {row.transaction_id: row for row in session.exec(
            select(table).where(table.transaction_id.in_([t.transaction_id for t in txns]))
        ).all()}
        for table in (Refund, Delivery)
    )
    agents, lines = _agent_names(session, user, list(txns)), lines_for(session, list(txns))
    return [{
        **purchase.transaction_summary(t),
        "items": line_dicts(lines[t.transaction_id]),
        "agent_name": agents.get(t.transaction_id),
        "refund_status": getattr(refunds.get(t.transaction_id), "status", None),
        "refund_amount_inr": getattr(refunds.get(t.transaction_id), "amount_inr", None),
        "delivery_status": getattr(deliveries.get(t.transaction_id), "status", None),
    } for t in txns]
