"""Defects found when all the December 2026 changes were reviewed together."""
from datetime import timedelta

import pytest
from sqlmodel import select

import auth.revocation as revocation
from models.audit import AuditEvent
from models.refund import Refund
from models.transaction import Transaction, TransactionState
from models.user import BuyerProfile
from payments.razorpay_adapter import PaymentLinkResult, PaymentStatus, RefundResult, razorpay_adapter
from services import order_email
from services.reconcile import check_open_payments
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import (  # noqa: F401
    pay_link, shop, signup, start, state_of, stub_status, webhook,
)
from utils.time import utc_now

S = TransactionState


class TestUnclearPayment:
    """One failed status check must not leave an unpaid order stuck as "payment unclear"."""

    @pytest.fixture
    def unclear(self, client, buyer, shop, monkeypatch):  # noqa: F811
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        stub_status(monkeypatch, PaymentStatus.UNKNOWN)
        assert client.post(f"/v1/payments/verify/{txn}", headers=buyer).json()["state"] == S.PAYMENT_UNKNOWN
        return txn

    def test_an_open_link_can_be_paid_or_cancelled_again(self, client, session, buyer, unclear, monkeypatch):  # noqa: F811
        stub_status(monkeypatch, PaymentStatus.CREATED)
        answer = client.post(f"/v1/payments/verify/{unclear}", headers=buyer).json()
        assert (answer["state"], answer["recovery_message"]) == (S.PAYMENT_LINK_CREATED, None)
        assert client.post(f"/v1/payments/cancel/{unclear}", headers=buyer).status_code == 200

    def test_the_regular_check_reopens_it_too(self, session, unclear, monkeypatch):
        order = session.exec(select(Transaction).where(Transaction.transaction_id == unclear)).one()
        order.razorpay_payment_link_id = "plink_real"
        session.add(order)
        session.commit()
        stub_status(monkeypatch, PaymentStatus.CREATED)
        assert check_open_payments(session, now=utc_now() + timedelta(minutes=10)) == 1
        assert state_of(session, unclear) == S.PAYMENT_LINK_CREATED

    def test_a_wrong_amount_still_waits_for_a_person(self, client, session, buyer, shop, monkeypatch):  # noqa: F811
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        stub_status(monkeypatch, PaymentStatus.PAID, amount_inr=1)
        client.post(f"/v1/payments/verify/{txn}", headers=buyer)
        stub_status(monkeypatch, PaymentStatus.CREATED)
        client.post(f"/v1/payments/verify/{txn}", headers=buyer)
        assert state_of(session, txn) == S.PAYMENT_UNKNOWN


class TestRefundWebhook:
    @pytest.fixture
    def lost(self, client, session, buyer, owner, monkeypatch):  # noqa: F811
        """A refund that Razorpay paid, although its answer never reached us."""
        monkeypatch.setattr(razorpay_adapter, "refund_payment", lambda *a: RefundResult(success=False, error="timeout"))
        txn = paid_order(client, buyer)
        refund = client.post("/v1/refunds/", headers=buyer, json={"transaction_id": txn, "amount_inr": 200}).json()
        assert client.post(f"/v1/refunds/{refund['refund_id']}/approve", headers=owner, json={}).status_code == 502
        return refund["refund_id"]

    def test_finds_the_refund_by_our_own_reference(self, client, session, lost):
        entity = {"id": "rfnd_rzp", "amount": 20000, "notes": {"refund_id": lost}}
        assert webhook(client, "refund.processed", "refund", entity).json()["matched"] is True
        session.expire_all()
        refund = session.exec(select(Refund)).one()
        assert (refund.status, refund.provider_refund_id, refund.amount_inr) == ("PROCESSED", "rfnd_rzp", 200)

    def test_unknown_refunds_are_not_matched(self, client, lost):
        assert webhook(client, "refund.processed", "refund", {"id": "x", "notes": []}).json()["matched"] is False
        assert webhook(client, "refund.processed", "refund", {"notes": {"refund_id": "other"}}).json()["matched"] is False

    def test_the_store_hears_about_a_refund_that_failed_later(self, client, buyer, owner, monkeypatch):  # noqa: F811
        subjects = []
        monkeypatch.setattr(order_email.settings, "smtp_host", "smtp.example.com")
        monkeypatch.setattr(order_email, "_send", lambda s, users, subject, *rest: subjects.append(subject))
        monkeypatch.setattr(razorpay_adapter, "refund_payment", lambda *a: RefundResult(success=True, refund_id="rfnd_1"))
        refund = client.post("/v1/refunds/", headers=buyer, json={"transaction_id": paid_order(client, buyer)}).json()
        client.post(f"/v1/refunds/{refund['refund_id']}/approve", headers=owner, json={})
        subjects.clear()
        webhook(client, "refund.failed", "refund", {"id": "rfnd_1"})
        assert subjects == ["Refund failed: Organic Raw Honey"]


def test_yesterdays_order_paid_today_counts_towards_todays_limit(client, session, buyer, shop):  # noqa: F811
    session.exec(select(BuyerProfile)).first().daily_limit_inr = 800
    session.commit()
    old, new = start(client, buyer), start(client, buyer)
    order = session.exec(select(Transaction).where(Transaction.transaction_id == old)).one()
    order.created_at = utc_now() - timedelta(days=2)
    session.add(order)
    session.commit()
    assert pay_link(client, buyer, old).status_code == 200
    assert client.get("/v1/buyers/me/policy", headers=buyer).json()["spent_today_inr"] == 449
    assert pay_link(client, buyer, new).json()["error"]["details"]["reason_codes"] == ["DAILY_LIMIT_EXCEEDED"]


def test_an_old_link_does_not_count_towards_todays_limit(client, session, buyer, shop):  # noqa: F811
    txn = start(client, buyer)
    pay_link(client, buyer, txn)
    for row in [*session.exec(select(Transaction)).all()]:
        row.created_at = utc_now() - timedelta(days=2)
        session.add(row)
    for event in session.exec(select(AuditEvent)).all():
        event.timestamp = utc_now() - timedelta(days=2)
        session.add(event)
    session.commit()
    assert client.get("/v1/buyers/me/policy", headers=buyer).json()["spent_today_inr"] == 0


def test_a_new_password_signs_out_devices_that_use_another_server_process(client):
    device, _ = signup(client, "asha@shop.com")
    changed = client.post("/v1/auth/change-password", headers=device, json={
        "current_password": "TestPass123!", "new_password": "NewPass456!",
    }).json()
    revocation._fallback_users.clear()  # another process, or this one after a restart, without Redis
    assert client.get("/v1/auth/me", headers=device).status_code == 401
    fresh = {"Authorization": f"Bearer {changed['access_token']}"}
    assert client.get("/v1/auth/me", headers=fresh).status_code == 200


class FlakyRedis:
    def __init__(self):
        self.calls = 0

    def fail(self, *args):
        self.calls += 1
        raise ConnectionError("down")

    mget = setex = fail


def test_redis_going_down_does_not_slow_every_request(monkeypatch):
    redis = FlakyRedis()
    monkeypatch.setattr(revocation, "_redis_client", redis)
    monkeypatch.setattr(revocation, "_redis_retry_at", 0.0)
    revocation.revoke_jti("jti_down", ttl_seconds=60)
    assert revocation.is_revoked("jti_down")
    assert not any(revocation.is_revoked(f"other_{i}") for i in range(5))
    assert redis.calls == 1


def test_sign_out_survives_redis_going_down_later(monkeypatch):
    class Working:
        setex = staticmethod(lambda *a: None)
    monkeypatch.setattr(revocation, "_redis_client", Working())
    revocation.revoke_jti("jti_kept", ttl_seconds=60)
    monkeypatch.setattr(revocation, "_redis_client", FlakyRedis())
    assert revocation.is_revoked("jti_kept")


@pytest.mark.parametrize("entity", [[1], "x", None, {"id": 5, "notes": {"transaction_id": 7}, "status": "paid", "amount_paid": "x"}])
def test_oddly_shaped_webhooks_are_recorded_not_retried_forever(client, entity):
    assert webhook(client, "payment_link.paid", "payment_link", entity).json()["matched"] is False
