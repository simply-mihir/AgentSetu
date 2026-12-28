"""Late payments, returned stock and return windows."""
from datetime import timedelta

import pytest
from sqlmodel import select

from models.audit import AuditEvent
from models.delivery import Delivery
from models.merchant import Product
from payments.razorpay_adapter import RefundResult, razorpay_adapter
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_features import buyer, owner, paid_order, set_refund_authority  # noqa: F401
from tests.integration.test_order_email import BUYER, OWNER, mail, subjects  # noqa: F401
from tests.integration.test_regressions import pay_link, shop, start, state_of, webhook  # noqa: F401
from utils.time import utc_now


def stock(session, product="honey"):
    session.expire_all()
    return session.exec(select(Product.inventory_count).where(Product.product_id == product)).one()


def ask(client, headers, txn, amount=None):
    r = client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "x", "amount_inr": amount}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def paid_webhook(client, txn, amount=449, event_id=None):
    return webhook(client, "payment_link.paid", "payment_link", {
        "id": "plink_1", "status": "paid", "amount_paid": amount * 100, "notes": {"transaction_id": txn},
    }, event_id=event_id)


def events(session, kind):
    session.expire_all()
    return session.exec(select(AuditEvent).where(AuditEvent.event_type == kind)).all()


class TestPaymentForAClosedOrder:
    @pytest.fixture
    def cancelled(self, client, buyer, owner):  # noqa: F811
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        assert client.post(f"/v1/payments/cancel/{txn}", headers=buyer).status_code == 200
        return txn

    def test_store_is_asked_once_to_refund_it(self, client, session, owner, cancelled, monkeypatch):  # noqa: F811
        for event_id in ("e1", "e2"):
            paid_webhook(client, cancelled, event_id=event_id)
        assert state_of(session, cancelled) == "CANCELLED"
        assert len(events(session, "payment.unexpected")) == 1
        refund = client.get("/v1/refunds/", headers=owner).json()["refunds"][0]
        assert (refund["status"], refund["amount_inr"]) == ("REQUESTED", 449)

        before = stock(session)
        monkeypatch.setattr(razorpay_adapter, "fetch_payment_link", lambda _: type("L", (), {"payment_id": "pay_sim_1"}))
        r = client.post(f"/v1/refunds/{refund['refund_id']}/approve", json={}, headers=owner)
        assert r.json()["status"] == "PROCESSED"
        assert stock(session) == before  # a closed order never took any
        revenue = client.get("/v1/analytics/shop/overview", headers=owner).json()["revenue"]
        assert (revenue["refunded_30d_inr"], revenue["net_30d_inr"]) == (0, 0)

    def test_both_sides_get_an_email(self, client, buyer, mail, cancelled):  # noqa: F811
        paid_webhook(client, cancelled)
        assert subjects(mail) == [(OWNER, "Payment for a closed order: Organic Raw Honey"),
                                  (BUYER, "Your payment came too late: Organic Raw Honey")]


def test_a_wrong_amount_is_recorded_once(client, session, buyer, shop):  # noqa: F811
    txn = start(client, buyer)
    pay_link(client, buyer, txn)
    for event_id in ("e1", "e2"):
        paid_webhook(client, txn, amount=1, event_id=event_id)
    assert state_of(session, txn) == "PAYMENT_UNKNOWN"
    assert len(events(session, "payment.amount_mismatch")) == 1
    paid_webhook(client, txn)  # a report with the right amount still counts
    assert state_of(session, txn) == "RECEIPT_ISSUED"


class TestStockAfterARefund:
    @pytest.fixture(autouse=True)
    def automatic(self, session, owner):  # noqa: F811
        set_refund_authority(session, "agent_allowed")

    def test_comes_back_if_nothing_was_sent(self, client, session, buyer):  # noqa: F811
        before = stock(session)
        txn = paid_order(client, buyer, quantity=1)
        assert stock(session) == before - 1
        assert ask(client, buyer, txn)["status"] == "PROCESSED"
        assert stock(session) == before

    def test_stays_gone_after_a_part_refund_or_once_sent(self, client, session, buyer, owner):  # noqa: F811
        before = stock(session)
        ask(client, buyer, paid_order(client, buyer), 100)
        sent = paid_order(client, buyer)
        client.post(f"/v1/delivery/{sent}/ship", json={}, headers=owner)
        ask(client, buyer, sent)
        assert stock(session) == before - 2

    def test_is_taken_again_if_the_refund_fails_later(self, client, session, buyer):  # noqa: F811
        before = stock(session)
        refund = ask(client, buyer, paid_order(client, buyer))
        for event, expected in (("refund.processed", 0), ("refund.failed", 1), ("refund.processed", 0)):
            webhook(client, event, "refund", {"id": refund["provider_refund_id"], "status": event[7:]}, event_id=f"{event}{expected}{stock(session)}")
            assert stock(session) == before - expected, event

    def test_items_the_store_never_had_do_not_appear(self, client, session, buyer):  # noqa: F811
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        honey = session.exec(select(Product).where(Product.product_id == "honey")).one()
        honey.inventory_count = 0  # sold elsewhere while the link was open
        session.add(honey)
        session.commit()
        paid_webhook(client, txn)
        assert state_of(session, txn) == "RECEIPT_ISSUED"
        assert len(events(session, "stock.short")) == 1
        razorpay_paid = RefundResult(success=True, refund_id="rfnd_1")
        with pytest.MonkeyPatch.context() as m:
            m.setattr(razorpay_adapter, "refund_payment", lambda *a: razorpay_paid)
            assert ask(client, buyer, txn)["status"] == "PROCESSED"
        assert stock(session) == 0


def test_store_hears_that_it_sold_too_many(client, session, buyer, mail):  # noqa: F811
    txn = start(client, buyer)
    pay_link(client, buyer, txn)
    honey = session.exec(select(Product).where(Product.product_id == "honey")).one()
    honey.inventory_count = 0
    session.add(honey)
    session.commit()
    paid_webhook(client, txn)
    assert "fewer than that in stock" in text(mail[1]) and "fewer" not in text(mail[0])


@pytest.mark.parametrize("sent,arrived,status", [
    (None, None, "PROCESSED"),  # paid a month ago, still not sent
    (20, 6, "PROCESSED"),       # slow parcel: the 7 days start when it arrives
    (20, 8, "REQUESTED"),
    (8, None, "PROCESSED"),     # nobody confirmed it: starts at the latest promised day
    (30, None, "REQUESTED"),
])
def test_return_window_starts_on_arrival(client, session, buyer, owner, sent, arrived, status):  # noqa: F811
    set_refund_authority(session, "agent_allowed")
    txn = paid_order(client, buyer)
    if sent:
        client.post(f"/v1/delivery/{txn}/ship", json={}, headers=owner)
    if arrived:
        client.post(f"/v1/delivery/{txn}/delivered", headers=buyer)
    paid = session.exec(select(AuditEvent).where(AuditEvent.event_type == "receipt.issued")).one()
    paid.timestamp = utc_now() - timedelta(days=30)
    delivery = session.exec(select(Delivery)).one()
    delivery.shipped_at = sent and utc_now() - timedelta(days=sent)
    delivery.delivered_at = arrived and utc_now() - timedelta(days=arrived)
    session.add_all([paid, delivery])
    session.commit()
    assert ask(client, buyer, txn)["status"] == status
