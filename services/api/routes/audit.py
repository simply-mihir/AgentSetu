"""
Audit trail routes — inspect all material agent and money actions.

SECURITY (C4 fix): All endpoints require authentication.
- Everyone sees the events of their own purchases.
- Merchant users also see the events of their merchants' orders.
- PLATFORM_ADMIN sees all events.
"""
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, or_, select

from audit import seals
from auth.dependencies import get_current_user
from database import get_session
from models.audit import AuditEvent
from models.transaction import Transaction
from models.user import User, UserRole
from services.access import merchant_ids_for
from services.purchase import load_json
from utils.numbers import MAX_NUMBER
from utils.time import iso_utc

router = APIRouter()


def visible_events(session: Session, user: User):
    """A query for the events this user may see. Filtering happens in the database,
    so LIMIT applies to the user's own events and not to everyone's."""
    query = select(AuditEvent)
    if user.role == UserRole.PLATFORM_ADMIN:
        return query
    condition = Transaction.buyer_id == user.user_id
    if user.role != UserRole.BUYER:
        condition = or_(condition, Transaction.merchant_id.in_(merchant_ids_for(session, user)))
    return query.where(AuditEvent.transaction_id.in_(select(Transaction.transaction_id).where(condition)))


def find_timeline(session: Session, user: User, reference: str) -> list[AuditEvent]:
    """All visible events for a correlation ID or a transaction ID, oldest first."""
    return list(session.exec(
        visible_events(session, user)
        .where(or_(AuditEvent.correlation_id == reference, AuditEvent.transaction_id == reference))
        .order_by(AuditEvent.timestamp, AuditEvent.id)
    ).all())


def serialize_event(e: AuditEvent) -> dict:
    return {
        "event_id": e.event_id,
        "transaction_id": e.transaction_id,
        "correlation_id": e.correlation_id,
        "timestamp": iso_utc(e.timestamp),
        "actor": e.actor,
        "event_type": e.event_type,
        "input_summary": load_json(e.input_summary, {}),
        "decision": e.decision,
        "reason_codes": load_json(e.reason_codes, []),
        "policy_result": e.policy_result,
        "payment_reference": e.payment_reference,
        "next_state": e.next_state,
        "result": e.result,
        "error_code": e.error_code,
    }


@router.get("/{correlation_id}", summary="Get complete audit timeline by correlation ID or transaction ID")
def get_audit_timeline(
    correlation_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    events = find_timeline(session, user, correlation_id)
    return {
        "correlation_id": correlation_id,
        "event_count": len(events),
        "integrity": seals.check(session, events[0].transaction_id) if events else None,
        "events": [serialize_event(e) for e in events],
    }


@router.get("/", summary="List recent audit events")
def list_audit_events(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=MAX_NUMBER),
    event_type: str | None = Query(None, max_length=60),
    decision: str | None = Query(None, max_length=30),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    query = visible_events(session, user)
    if event_type:
        query = query.where(AuditEvent.event_type == event_type)
    if decision:
        query = query.where(AuditEvent.decision == decision.upper())
    events = session.exec(
        query.order_by(AuditEvent.timestamp.desc(), AuditEvent.id.desc()).offset(offset).limit(limit)
    ).all()
    return {"count": len(events), "events": [serialize_event(e) for e in events]}
