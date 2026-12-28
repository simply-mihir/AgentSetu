"""Refunding part of an order, and never paying a refund twice."""
import pytest
from sqlmodel import select

from models.refund import Refund
from payments.razorpay_adapter import RazorpayAdapter, RefundResult, razorpay_adapter
from tests.integration.test_features import buyer, owner, paid_order, set_refund_authority  # noqa: F401
from tests.integration.test_regressions import shop  # noqa: F401


def request(client, headers, txn, amount=None):
    return client.post("/v1/refunds/", headers=headers,
                       json={"transaction_id": txn, "reason": "one was broken", "amount_inr": amount})


def approve(client, headers, refund_id, amount=None):
    return client.post(f"/v1/refunds/{refund_id}/approve", headers=headers, json={"amount_inr": amount})


@pytest.fixture
def paid(monkeypatch):
    """The amounts sent to the payment provider."""
    amounts = []
    monkeypatch.setattr(razorpay_adapter, "refund_payment", lambda payment, amount, ref: (
        amounts.append(amount) or RefundResult(success=True, refund_id=f"rfnd_{len(amounts)}")))
    return amounts


def test_buyer_asks_for_a_part(client, buyer, owner, paid):  # noqa: F811
    refund = request(client, buyer, paid_order(client, buyer), 100).json()
    assert refund["amount_inr"] == 100
    assert approve(client, owner, refund["refund_id"]).json()["status"] == "PROCESSED"
    assert paid == [100]


def test_store_pays_less_than_asked(client, buyer, owner, paid):  # noqa: F811
    txn = paid_order(client, buyer)
    refund = request(client, buyer, txn).json()
    assert refund["amount_inr"] == 449
    assert approve(client, owner, refund["refund_id"], 450).status_code == 400
    assert approve(client, owner, refund["refund_id"], 200).json()["amount_inr"] == 200
    assert paid == [200]
    revenue = client.get("/v1/analytics/shop/overview", headers=owner).json()["revenue"]
    assert (revenue["refunded_30d_inr"], revenue["net_30d_inr"]) == (200, 249)
    row = client.get("/v1/transactions/", headers=buyer).json()[0]
    assert (row["refund_status"], row["refund_amount_inr"], row["amount_inr"]) == ("PROCESSED", 200, 449)
    assert request(client, buyer, txn, 100).status_code == 409  # one refund per order


def test_store_cannot_pay_more_than_the_buyer_asked(client, buyer, owner, paid):  # noqa: F811
    refund = request(client, buyer, paid_order(client, buyer), 100).json()
    assert approve(client, owner, refund["refund_id"], 101).json()["error"]["details"]["max_amount_inr"] == 100
    assert paid == []


@pytest.mark.parametrize("amount,status", [(450, 400), (0, 422), (-5, 422), (1.5, 422)])
def test_impossible_amounts_are_refused(client, buyer, owner, paid, amount, status):  # noqa: F811
    assert request(client, buyer, paid_order(client, buyer), amount).status_code == status


def test_automatic_part_refund(client, session, buyer, owner, paid):  # noqa: F811
    set_refund_authority(session, "agent_allowed")
    assert request(client, buyer, paid_order(client, buyer), 49).json()["status"] == "PROCESSED"
    assert paid == [49]


@pytest.mark.parametrize("amount,status", [(100, 200), (None, 409)])
def test_only_a_full_refund_stops_the_delivery(client, session, buyer, owner, paid, amount, status):  # noqa: F811
    set_refund_authority(session, "agent_allowed")
    txn = paid_order(client, buyer)
    request(client, buyer, txn, amount)
    assert client.post(f"/v1/delivery/{txn}/ship", json={"carrier": "India Post"}, headers=owner).status_code == status


class FakeRazorpay:
    """Keeps refunds like Razorpay does. The first call pays but its answer gets lost."""

    def __init__(self):
        self.payment, self.items, self.lose_answer = self, [{"id": "other", "notes": [], "status": "processed", "amount": 1}], True

    def fetch_multiple_refund(self, payment_id, **_):
        return {"items": self.items}

    def refund(self, payment_id, data, **_):
        self.items.append({"id": f"rfnd_{len(self.items)}", "status": "processed", **data})
        if self.lose_answer:
            self.lose_answer = False
            raise TimeoutError("no answer")
        return self.items[-1]


@pytest.fixture
def razorpay(monkeypatch):
    fake = FakeRazorpay()
    monkeypatch.setattr(RazorpayAdapter, "client", fake)
    return fake


def test_a_retry_after_a_lost_answer_does_not_pay_twice(client, session, buyer, owner, razorpay, monkeypatch):  # noqa: F811
    refund = request(client, buyer, paid_order(client, buyer), 200).json()
    real = razorpay_adapter.refund_payment
    monkeypatch.setattr(razorpay_adapter, "refund_payment", lambda payment, *rest: real("pay_real", *rest))
    assert approve(client, owner, refund["refund_id"]).status_code == 502
    # The second try asks for less, but the first one had already paid 200.
    assert approve(client, owner, refund["refund_id"], 50).json()["amount_inr"] == 200
    assert [i["amount"] for i in razorpay.items[1:]] == [20000]
    session.expire_all()
    assert session.exec(select(Refund)).one().provider_refund_id == "rfnd_1"


def test_a_refund_that_really_failed_is_paid_again(razorpay):
    razorpay.lose_answer = False
    razorpay.items.append({"id": "x", "notes": {"refund_id": "r1"}, "status": "failed", "amount": 5000})
    assert razorpay_adapter.refund_payment("pay_1", 50, "r1").refund_id == "rfnd_2"


def test_nothing_is_paid_if_earlier_refunds_cannot_be_checked(razorpay, monkeypatch):
    def down(*a, **k):
        raise TimeoutError
    monkeypatch.setattr(razorpay, "fetch_multiple_refund", down)
    assert razorpay_adapter.refund_payment("pay_1", 50, "r1").success is False
    assert len(razorpay.items) == 1
