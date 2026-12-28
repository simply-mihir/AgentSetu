"""Orders are settled by the regular check when a webhook never arrives."""
from datetime import timedelta

import pytest
from sqlmodel import select

from config import settings
from models.audit import AuditEvent
from models.transaction import Transaction, TransactionState
from payments.razorpay_adapter import PaymentLinkResult, PaymentStatus, razorpay_adapter
from services import reconcile
from services.reconcile import check_open_payments
from tests.integration.test_regressions import pay_link, shop, signup, start  # noqa: F401
from utils.time import utc_now

LATER = timedelta(minutes=10)


@pytest.fixture
def order(client, session, shop):  # noqa: F811
    """An unpaid order with a link at the real provider."""
    headers = signup(client, "buyer@shop.com")[0]
    txn_id = start(client, headers)
    pay_link(client, headers, txn_id)
    txn = session.exec(select(Transaction).where(Transaction.transaction_id == txn_id)).one()
    txn.razorpay_payment_link_id = "plink_real"
    session.add(txn)
    session.commit()
    return txn


@pytest.fixture
def provider(monkeypatch):
    """Set what the provider answers; `calls` lists what was asked."""
    class Provider:
        calls: list[str] = []
        answer = PaymentLinkResult(success=True, status=PaymentStatus.CREATED)

        def fetch(self, link_id):
            self.calls.append(link_id)
            return self.answer

        def says(self, status, **kw):
            self.answer = PaymentLinkResult(success=kw.pop("success", True), status=status, **kw)

    stub = Provider()
    stub.calls = []
    monkeypatch.setattr(razorpay_adapter, "fetch_payment_link", stub.fetch)
    return stub


def check(session, after=LATER, **kw):
    return check_open_payments(session, now=utc_now() + after, **kw)


def test_missed_payment_is_recorded_once(session, order, provider):
    provider.says(PaymentStatus.PAID, amount_inr=order.amount_inr, payment_id="pay_1")
    assert check(session) == 1
    session.refresh(order)
    assert (order.state, order.razorpay_payment_id) == (TransactionState.RECEIPT_ISSUED, "pay_1")
    assert check(session) == 0
    receipts = session.exec(select(AuditEvent).where(AuditEvent.event_type == "receipt.issued")).all()
    assert len(receipts) == 1


def test_expired_link_closes_the_order(session, order, provider):
    provider.says(PaymentStatus.EXPIRED)
    assert check(session) == 1
    session.refresh(order)
    assert order.state == TransactionState.RECOVERY_PROPOSED


@pytest.mark.parametrize("status,success", [(PaymentStatus.CREATED, True), (PaymentStatus.UNKNOWN, False)])
def test_open_link_or_provider_outage_changes_nothing(session, order, provider, status, success):
    provider.says(status, success=success)
    assert check(session) == 0
    session.refresh(order)
    assert order.state == TransactionState.PAYMENT_LINK_CREATED


def test_wrong_amount_is_reported_once(session, order, provider):
    provider.says(PaymentStatus.PAID, amount_inr=1, payment_id="pay_1")
    assert check(session) == 1
    session.refresh(order)
    assert order.state == TransactionState.PAYMENT_UNKNOWN
    check(session)
    assert len(provider.calls) == 1


def test_only_asks_about_orders_worth_asking_about(session, order, provider):
    check(session, after=timedelta(0))                                  # the webhook may still arrive
    check(session, after=timedelta(days=2), max_age=reconcile.RECENT)   # left for the occasional full check
    check(session, after=timedelta(days=31))                            # abandoned
    order.razorpay_payment_link_id = "plink_sim_1"
    session.add(order)
    session.commit()
    check(session)                                                      # simulated: nothing to ask
    assert provider.calls == []


def test_stops_when_the_provider_is_down(session, order, provider):
    for i in range(5):
        session.add(Transaction(
            transaction_id=f"txn_{i}", state=TransactionState.PAYMENT_LINK_CREATED, razorpay_payment_link_id=f"plink_{i}",
        ))
    session.commit()
    provider.says(PaymentStatus.UNKNOWN, success=False)
    check(session)
    assert len(provider.calls) == reconcile.MAX_FAILURES


def test_background_check_needs_real_payments(monkeypatch):
    assert reconcile.start_payment_checks() is None  # demo key
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_real")
    monkeypatch.setattr(settings, "payment_check_minutes", 0)
    assert reconcile.start_payment_checks() is None
    monkeypatch.setattr(settings, "payment_check_minutes", 5)
    stop = reconcile.start_payment_checks()
    assert stop is not None
    stop.set()
