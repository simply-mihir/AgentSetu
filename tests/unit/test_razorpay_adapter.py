"""The adapter against the real Razorpay SDK, with only the network faked.

Replacing the adapter or its client with a mock hides changes in the SDK's
method signatures, so these tests must keep using the real client.
"""
import json
import time

import pytest
import requests

from config import settings
from payments.razorpay_adapter import PaymentStatus, RazorpayAdapter


@pytest.fixture
def calls(monkeypatch):
    """Records each request and answers with the next item in `calls.replies`."""
    class Calls(list):
        replies: list = []

    seen = Calls()

    def request(self, method, url, **kwargs):
        seen.append((method.upper(), url.split("/v1/")[1], json.loads(kwargs.get("data") or "{}"), kwargs.get("timeout")))
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(seen.replies.pop(0)).encode()
        return response

    monkeypatch.setattr(requests.Session, "request", request)
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_unit")
    return seen


def test_create_payment_link(calls):
    calls.replies = [{"id": "plink_1", "short_url": "https://rzp.io/x", "status": "created"}]
    result = RazorpayAdapter().create_payment_link(120, "Shop", "Notebook", "txn_1")
    assert result.success, result.error
    assert result.payment_link_url == "https://rzp.io/x"
    method, path, body, timeout = calls[0]
    assert (method, path, body["amount"], bool(timeout)) == ("POST", "payment_links", 12000, True)
    assert body["notify"] == {"sms": False, "email": False}
    assert 23 * 3600 < body["expire_by"] - time.time() <= 24 * 3600


def test_fetch_paid_link(calls):
    calls.replies = [{
        "status": "paid", "amount_paid": 12000, "payments": [{"payment_id": "pay_1", "status": "captured"}],
    }]
    result = RazorpayAdapter().fetch_payment_link("plink_1")
    assert (result.status, result.amount_inr, result.payment_id) == (PaymentStatus.PAID, 120, "pay_1")


def test_cancel_payment_link(calls):
    calls.replies = [{"status": "cancelled"}]
    assert RazorpayAdapter().cancel_payment_link("plink_1") is True
    assert calls[0][:2] == ("POST", "payment_links/plink_1/cancel")


def test_refund_payment(calls):
    calls.replies = [{"items": []}, {"id": "rfnd_1"}]
    result = RazorpayAdapter().refund_payment("pay_1", 120, "rfnd_local")
    assert result.success, result.error
    assert result.refund_id == "rfnd_1"
    assert calls[0][:2] == ("GET", "payments/pay_1/refunds")  # was it paid by an earlier attempt?
    method, path, body, timeout = calls[1]
    assert (method, path, bool(timeout)) == ("POST", "payments/pay_1/refund", True)
    assert body == {"amount": 12000, "notes": {"refund_id": "rfnd_local"}}
