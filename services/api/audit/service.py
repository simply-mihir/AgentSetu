"""
Audit Service — append-only event store.
Every material agent and money action must be recorded here.
"""
import json
import logging
from datetime import datetime

from sqlmodel import Session, select

from audit.seals import add_seal
from models.audit import AuditEvent
from models.transaction import Transaction
from services.access import hold
from utils.time import utc_now

logger = logging.getLogger(__name__)


class AuditService:
    def record(
        self,
        session: Session,
        transaction_id: str,
        correlation_id: str,
        actor: str,
        event_type: str,
        input_summary: dict | None = None,
        decision: str | None = None,
        reason_codes: list[str] | None = None,
        policy_result: str | None = None,
        payment_reference: str | None = None,
        next_state: str | None = None,
        result: str | None = None,
        error_code: str | None = None,
        metadata: dict | None = None,
        flush_only: bool = False,
        timestamp: datetime | None = None,
    ) -> AuditEvent:
        """Record an audit event.

        L2 FIX: When flush_only=True, the event is flushed to the DB but not
        committed — the caller's enclosing transaction handles the commit.
        Use this inside payment/webhook handlers that already commit at the end.
        `timestamp` is only for the invented history of demo stores.
        Default (flush_only=False) commits immediately for standalone audit events.
        """
        event = AuditEvent(
            transaction_id=transaction_id,
            correlation_id=correlation_id,
            actor=actor,
            event_type=event_type,
            input_summary=json.dumps(input_summary or {}),
            decision=decision,
            reason_codes=json.dumps(reason_codes or []),
            policy_result=policy_result,
            payment_reference=payment_reference,
            next_state=next_state,
            result=result,
            error_code=error_code,
            metadata_json=json.dumps(metadata or {}),
            timestamp=timestamp or utc_now(),
        )
        session.add(event)
        session.flush()
        # One event of an order at a time, so that each seal builds on the one before it.
        hold(session, Transaction.transaction_id == transaction_id)
        add_seal(session, event)
        if not flush_only:
            session.commit()
            session.refresh(event)
        logger.info(
            f"AUDIT [{event.event_id}] {event_type} | txn={transaction_id} | "
            f"actor={actor} | decision={decision}"  # not the result: it can hold what a buyer wrote
        )
        return event

    def get_timeline(
        self,
        session: Session,
        correlation_id: str
    ) -> list[AuditEvent]:
        events = session.exec(
            select(AuditEvent)
            .where(AuditEvent.correlation_id == correlation_id)
            .order_by(AuditEvent.timestamp, AuditEvent.id)
        ).all()
        return list(events)

    def get_by_transaction(
        self,
        session: Session,
        transaction_id: str
    ) -> list[AuditEvent]:
        events = session.exec(
            select(AuditEvent)
            .where(AuditEvent.transaction_id == transaction_id)
            .order_by(AuditEvent.timestamp, AuditEvent.id)
        ).all()
        return list(events)


# Singleton
audit_service = AuditService()
