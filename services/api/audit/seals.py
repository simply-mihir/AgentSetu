"""
Seals that show whether the audit trail was changed afterwards.

Each event of an order is sealed with a keyed hash over its content and the seal
before it. Changing, removing, adding or reordering events in the database breaks the
chain, and nobody can repair it without the server's key. One gap remains: someone who
can delete rows could remove the last events together with their seals. A copy of the
latest seal, which the API returns, proves that too.
"""
import hashlib
import hmac
import json

from sqlmodel import Session, col, select

from config import settings
from models.audit import AuditEvent, AuditSeal

_FIELDS = (
    "event_id", "transaction_id", "correlation_id", "actor", "event_type", "input_summary", "decision", "reason_codes",
    "policy_result", "payment_reference", "next_state", "result", "error_code", "metadata_json",
)


def _mac(purpose: str, *parts: object) -> str:
    key = f"agentsetu-audit:{settings.encryption_key or settings.effective_secret_key}".encode()
    return hmac.new(key, json.dumps([purpose, *parts]).encode(), hashlib.sha256).hexdigest()


def _key_id() -> str:
    """Tells a changed key apart from a changed event, without revealing the key."""
    return _mac("key")[:12]


def _digest(event: AuditEvent) -> str:
    return _mac("event", event.timestamp.isoformat(), *(getattr(event, field) for field in _FIELDS))


def _link(transaction_id: str, position: int, previous: str, digest: str) -> str:
    return _mac("seal", transaction_id, position, previous, digest)


def _chain(session: Session, transaction_id: str) -> list[AuditSeal]:
    return list(session.exec(select(AuditSeal).where(AuditSeal.transaction_id == transaction_id)
                             .order_by(col(AuditSeal.position))).all())


def add_seal(session: Session, event: AuditEvent) -> None:
    """The event is flushed, and the caller holds the lock on its order."""
    last = session.exec(select(AuditSeal).where(AuditSeal.transaction_id == event.transaction_id)
                        .order_by(col(AuditSeal.position).desc()).limit(1)).first()
    position, previous = (last.position + 1, last.seal) if last else (1, "")
    digest = _digest(event)
    session.add(AuditSeal(event_id=event.event_id, transaction_id=event.transaction_id, position=position, digest=digest,
                          seal=_link(event.transaction_id, position, previous, digest), key_id=_key_id()))
    session.flush()


def _is_redacted(seal: AuditSeal, digest: str) -> bool:
    return seal.redaction is not None and hmac.compare_digest(seal.redaction, _mac("redacted", seal.seal, digest))


def _sealed_events(session: Session, condition):
    return session.exec(select(AuditEvent, AuditSeal).join(AuditSeal, AuditSeal.event_id == AuditEvent.event_id)
                        .where(condition).execution_options(populate_existing=True)).all()


def unchanged_events(session: Session, condition) -> set[str]:
    """Ask before removing personal data. Events that were tampered with must not pass as redacted later."""
    return {event.event_id for event, seal in _sealed_events(session, condition)
            if hmac.compare_digest(seal.digest, digest := _digest(event)) or _is_redacted(seal, digest)}


def mark_redacted(session: Session, event_ids: set[str]) -> None:
    """Personal data was removed from these on purpose. The chain stays, and so does the proof of the removal."""
    for event, seal in _sealed_events(session, col(AuditEvent.event_id).in_(event_ids)):
        if not hmac.compare_digest(seal.digest, digest := _digest(event)):
            seal.redaction = _mac("redacted", seal.seal, digest)
            session.add(seal)


def check(session: Session, transaction_id: str) -> dict:
    """
    `status` is "intact", "changed", "unsealed" (all from before seals existed) or
    "unknown_key" (sealed with a key the server no longer has).
    """
    events = {event.event_id: event for event in session.exec(
        select(AuditEvent).where(AuditEvent.transaction_id == transaction_id).order_by(col(AuditEvent.id))
        .execution_options(populate_existing=True)).all()}
    chain = _chain(session, transaction_id)
    result: dict = {"status": "intact", "sealed": len(chain), "unsealed": 0, "redacted": 0, "changed_event_id": None,
              "seal": chain[-1].seal if chain else None}
    if not chain:
        return {**result, "status": "unsealed", "unsealed": len(events)}
    if any(seal.key_id != _key_id() for seal in chain):
        return {**result, "status": "unknown_key"}

    previous = ""
    for position, seal in enumerate(chain, start=1):
        event = events.pop(seal.event_id, None)
        linked = seal.position == position and hmac.compare_digest(
            seal.seal, _link(transaction_id, position, previous, seal.digest))
        if not event or not linked:
            return {**result, "status": "changed", "changed_event_id": seal.event_id}
        digest = _digest(event)
        if _is_redacted(seal, digest):
            result["redacted"] += 1
        elif not hmac.compare_digest(seal.digest, digest):
            return {**result, "status": "changed", "changed_event_id": seal.event_id}
        previous = seal.seal

    # Older events come before the first seal. Anything after it was added past the audit service.
    first = session.exec(select(AuditEvent.id).where(AuditEvent.event_id == chain[0].event_id)).one()
    for event in events.values():
        if (event.id or 0) > (first or 0):
            return {**result, "status": "changed", "changed_event_id": event.event_id}
    return {**result, "unsealed": len(events)}
