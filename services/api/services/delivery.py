"""
Delivery addresses and shipping status.

An address is personal data: it is never written to the audit trail, and a
merchant sees it only once the order is paid.
"""
import re
from typing import Annotated

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)
from sqlmodel import Session, select

from audit.service import audit_service
from errors import APIError, ErrorCode
from models.delivery import Delivery, DeliveryStatus
from models.refund import Refund, RefundStatus
from models.transaction import Transaction, TransactionState
from models.user import User, UserRole
from services import order_email, tax
from services.access import load_transaction, merchant_ids_for
from utils.states import state_name
from utils.time import iso_utc, utc_now

S = TransactionState
CLOSED = (S.CANCELLED, S.RECOVERY_PROPOSED, S.PAYMENT_FAILED, S.VERIFIED_FAILED)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class Address(BaseModel):
    """An address in India."""
    recipient_name: Text
    phone: str = Field(max_length=20)
    line1: Text
    line2: OptionalText = ""
    city: Text
    state: Text
    postal_code: str = Field(max_length=10)

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        match = re.fullmatch(r"(?:\+?91|0)?([6-9]\d{9})", re.sub(r"[\s()-]", "", value))
        if not match:
            raise ValueError("Enter a 10-digit Indian mobile number")
        return match.group(1)

    @field_validator("state")
    @classmethod
    def _state(cls, value: str) -> str:
        name = state_name(value)
        if not name:
            raise ValueError("Choose an Indian state or union territory")
        return name

    @field_validator("postal_code")
    @classmethod
    def _postal_code(cls, value: str) -> str:
        value = re.sub(r"\s", "", value)
        if not re.fullmatch(r"[1-9]\d{5}", value):
            raise ValueError("Enter a 6-digit PIN code")
        return value


class Shipment(BaseModel):
    carrier: OptionalText = ""
    tracking_number: OptionalText = ""
    tracking_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""

    @field_validator("tracking_url")
    @classmethod
    def _web_link(cls, value: str) -> str:
        # The buyer clicks this, so "javascript:" and the like must not get through.
        if value and not re.match(r"https?://[^\s/]", value, re.I):
            raise ValueError("The tracking link must start with http:// or https://")
        return value


def find_delivery(session: Session, transaction_id: str) -> Delivery | None:
    return session.exec(select(Delivery).where(Delivery.transaction_id == transaction_id)).first()


def saved_address(session: Session, user_id: str) -> Address | None:
    """The address of the buyer's latest order."""
    last = session.exec(
        select(Delivery).where(Delivery.buyer_id == user_id).order_by(Delivery.id.desc())
    ).first()
    if not last:
        return None
    try:
        return Address(**{name: getattr(last, name) for name in Address.model_fields})
    except ValidationError:
        return None  # saved before the state was checked, so the buyer has to give it again


def delivery_for(session: Session, user: User, txn: Transaction) -> dict | None:
    """What this user may know about the delivery. The caller has checked access to the order."""
    delivery = find_delivery(session, txn.transaction_id)
    if not delivery:
        return None
    paid = txn.state in (S.RECEIPT_ISSUED, S.PAYMENT_SUCCESS)
    may_see = paid or txn.buyer_id == user.user_id or user.role == UserRole.PLATFORM_ADMIN
    return {
        "status": delivery.status,
        "address": {name: getattr(delivery, name) for name in Address.model_fields} if may_see else None,
        "carrier": delivery.carrier,
        "tracking_number": delivery.tracking_number,
        "tracking_url": delivery.tracking_url,
        "shipped_at": iso_utc(delivery.shipped_at),
        "delivered_at": iso_utc(delivery.delivered_at),
    }


def _record(session: Session, txn: Transaction, actor: str, event_type: str, **summary) -> None:
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id, actor=actor,
        event_type=event_type, input_summary=summary, flush_only=True,
    )


def _write_address(session: Session, txn: Transaction, address: Address, actor: str, source: str) -> Delivery:
    delivery = find_delivery(session, txn.transaction_id)
    if delivery:
        delivery.sqlmodel_update(address.model_dump())
        delivery.updated_at = utc_now()
    else:
        delivery = Delivery(transaction_id=txn.transaction_id, buyer_id=txn.buyer_id or actor, **address.model_dump())
    session.add(delivery)
    tax.change_recipient(session, delivery)
    _record(session, txn, actor, "delivery.address_saved", source=source)
    return delivery


def require_address(session: Session, txn: Transaction, buyer_id: str) -> None:
    """Before payment: make sure the order has an address, using the buyer's last one if there is none."""
    if find_delivery(session, txn.transaction_id):
        return
    address = saved_address(session, buyer_id)
    if not address:
        raise APIError(ErrorCode.ADDRESS_REQUIRED, "Where should this order be delivered? Add an address first.", 400)
    _write_address(session, txn, address, buyer_id, source="previous_order")


def set_address(session: Session, user: User, transaction_id: str, address: Address) -> dict | None:
    """The buyer can change the address until the order is sent."""
    txn = load_transaction(session, user, transaction_id, buyer_action=True, lock=True)
    if txn.state in CLOSED:
        raise APIError(ErrorCode.INVALID_STATE, "This order is closed.", 400)
    delivery = find_delivery(session, transaction_id)
    if delivery and delivery.status != DeliveryStatus.PENDING:
        raise APIError(ErrorCode.INVALID_STATE, "This order has already been sent, so its address cannot change.", 409)
    _write_address(session, txn, address, user.user_id, source="buyer")
    session.commit()
    return delivery_for(session, user, txn)


def _load_paid(session: Session, user: User, transaction_id: str) -> tuple[Transaction, Delivery]:
    txn = load_transaction(session, user, transaction_id, lock=True)
    if txn.state != S.RECEIPT_ISSUED:
        raise APIError(ErrorCode.INVALID_STATE, "This order has not been paid.", 400)
    delivery = find_delivery(session, transaction_id)
    if not delivery:
        raise APIError(ErrorCode.ADDRESS_REQUIRED, "The buyer has not given an address for this order yet.", 400)
    return txn, delivery


def ship(session: Session, user: User, transaction_id: str, shipment: Shipment) -> dict | None:
    """Anyone who works for the store marks an order as sent, or corrects its tracking details."""
    txn, delivery = _load_paid(session, user, transaction_id)
    if user.role != UserRole.PLATFORM_ADMIN and txn.merchant_id not in merchant_ids_for(session, user):
        raise APIError(ErrorCode.FORBIDDEN, "Only the store can mark an order as sent.", 403)
    if delivery.status == DeliveryStatus.DELIVERED:
        raise APIError(ErrorCode.INVALID_STATE, "This order has already been delivered.", 409)
    refund = session.exec(select(Refund).where(Refund.transaction_id == transaction_id)).first()
    fully_refunded = refund and refund.status == RefundStatus.PROCESSED and refund.amount_inr >= (txn.amount_inr or 0)
    if fully_refunded and delivery.status == DeliveryStatus.PENDING:
        raise APIError(ErrorCode.INVALID_STATE, "This order was refunded, so it should not be sent.", 409)

    first_time = delivery.status == DeliveryStatus.PENDING
    delivery.sqlmodel_update(shipment.model_dump())
    delivery.status, delivery.updated_at = DeliveryStatus.SHIPPED, utc_now()
    delivery.shipped_at = delivery.shipped_at or utc_now()
    session.add(delivery)
    _record(session, txn, user.user_id, "delivery.shipped",
            carrier=shipment.carrier, tracking_number=shipment.tracking_number)
    if first_time:  # correcting a tracking number is not worth another email
        order_email.order_shipped(session, txn, delivery)
    session.commit()
    return delivery_for(session, user, txn)


def confirm_delivered(session: Session, user: User, transaction_id: str) -> dict | None:
    """The store or the buyer says the order arrived."""
    txn, delivery = _load_paid(session, user, transaction_id)
    if delivery.status == DeliveryStatus.PENDING:
        raise APIError(ErrorCode.INVALID_STATE, "This order has not been sent yet.", 409)
    if delivery.status == DeliveryStatus.SHIPPED:
        delivery.status = DeliveryStatus.DELIVERED
        delivery.delivered_at = delivery.updated_at = utc_now()
        session.add(delivery)
        _record(session, txn, user.user_id, "delivery.delivered")
        session.commit()
    return delivery_for(session, user, txn)
