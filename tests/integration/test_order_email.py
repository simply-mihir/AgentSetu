"""Who gets which email about an order."""
import pytest
from sqlmodel import select

from models.user import User
from payments.razorpay_adapter import RefundResult, razorpay_adapter
from services.order_email import _inr
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_features import buyer, owner, paid_order, set_refund_authority  # noqa: F401
from tests.integration.test_regressions import pay_link, shop, start, webhook  # noqa: F401

BUYER, OWNER = "buyer@shop.com", "owner@shop.com"


@pytest.fixture
def mail(session, buyer, owner, outbox):  # noqa: F811
    """A buyer and a store owner with confirmed addresses, and an empty outbox."""
    for user in session.exec(select(User)).all():
        user.email_verified = True
        session.add(user)
    session.commit()
    outbox.clear()
    return outbox


def subjects(mail):
    found = [(m["To"], str(m["Subject"])) for m in mail]
    mail.clear()
    return found


def refund(client, headers, txn):
    return client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "broken"}, headers=headers).json()


def decide(client, headers, refund_id, action, note=""):
    return client.post(f"/v1/refunds/{refund_id}/{action}", json={"note": note}, headers=headers)


def test_payment_sends_a_receipt_and_tells_the_store(client, buyer, mail):  # noqa: F811
    txn = paid_order(client, buyer, "turmeric", quantity=2)
    assert "₹378" in text(mail[0]) and f"/buyer/receipt?txn={txn}" in text(mail[0])
    assert "Test Street" not in "".join(text(m) for m in mail)  # an address does not belong in an inbox
    assert subjects(mail) == [(BUYER, "Your receipt: Turmeric Powder"), (OWNER, "New order: 2 × Turmeric Powder")]


def test_a_repeated_webhook_sends_nothing_more(client, buyer, mail):  # noqa: F811
    txn = start(client, buyer)
    link = pay_link(client, buyer, txn).json()["payment_link_id"]
    for event_id in ("e1", "e2"):
        webhook(client, "payment_link.paid", "payment_link", {
            "id": link, "status": "paid", "amount_paid": 44900, "notes": {"transaction_id": txn},
        }, event_id=event_id)
    assert len(mail) == 2


def test_unconfirmed_addresses_get_nothing(client, buyer, owner, outbox):  # noqa: F811
    outbox.clear()
    paid_order(client, buyer)
    assert outbox == []


def test_shipping_is_announced_once(client, buyer, owner, mail):  # noqa: F811
    txn = paid_order(client, buyer)
    mail.clear()
    for number in ("AB1", "AB2"):
        client.post(f"/v1/delivery/{txn}/ship", json={"carrier": "India Post", "tracking_number": number}, headers=owner)
    assert "with India Post. Tracking number: AB1." in text(mail[0])
    assert subjects(mail) == [(BUYER, "On its way: Organic Raw Honey")]


def test_refund_request_and_decision(client, buyer, owner, mail):  # noqa: F811
    first, second = paid_order(client, buyer), paid_order(client, buyer)
    mail.clear()
    declined, accepted = refund(client, buyer, first), refund(client, buyer, second)
    assert "broken" in text(mail[0])
    assert subjects(mail) == [(OWNER, "Refund requested: Organic Raw Honey")] * 2
    decide(client, owner, declined["refund_id"], "reject", "Opened already")
    assert "Opened already" in text(mail[0])
    decide(client, owner, accepted["refund_id"], "approve")
    assert subjects(mail) == [(BUYER, "Refund declined: Organic Raw Honey"), (BUYER, "Refunded: Organic Raw Honey")]


def test_an_automatic_refund_does_not_ask_the_store(client, session, buyer, mail):  # noqa: F811
    set_refund_authority(session, "agent_allowed")
    txn = paid_order(client, buyer)
    mail.clear()
    refund(client, buyer, txn)
    assert subjects(mail) == [(BUYER, "Refunded: Organic Raw Honey")]


def test_a_failed_automatic_refund_does(client, session, buyer, mail, monkeypatch):  # noqa: F811
    set_refund_authority(session, "agent_allowed")
    txn = paid_order(client, buyer)
    mail.clear()
    monkeypatch.setattr(razorpay_adapter, "refund_payment", lambda *a: RefundResult(success=False, error="x"))
    refund(client, buyer, txn)
    assert subjects(mail) == [(OWNER, "Refund requested: Organic Raw Honey")]


@pytest.mark.parametrize("amount,shown", [(0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (123456, "₹1,23,456"), (12345678, "₹1,23,45,678")])
def test_amounts_use_indian_grouping(amount, shown):
    assert _inr(amount) == shown
