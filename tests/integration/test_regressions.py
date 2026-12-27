"""
Regression tests for defects found in the December 2026 audit.

Each test describes behaviour that was wrong before the fix. They run fully
offline: conftest configures the simulated payment provider and the rule-based
intent parser.
"""
import hashlib
import hmac
import json

import pytest
from sqlmodel import select

from models.audit import AuditEvent
from models.merchant import Merchant, Product
from models.merchant_user import MerchantUser, MerchantUserRole
from models.transaction import Transaction, TransactionState
from models.user import BuyerProfile
from payments.razorpay_adapter import PaymentLinkResult, PaymentStatus, razorpay_adapter

SECRET = "test_webhook_secret"


# ── Helpers ─────────────────────────────────────────────────────────────────

def signup(client, email, role="BUYER"):
    r = client.post("/v1/auth/signup", json={"email": email, "password": "TestPass123!", "role": role})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user_id"]


@pytest.fixture
def shop(session):
    session.add(Merchant(
        merchant_id="shop", name="Shop", category="grocery",
        max_autonomous_spend_inr=500, approval_threshold_inr=1500,
    ))
    session.commit()
    for pid, name, cat, price, stock in [
        ("honey", "Organic Raw Honey", "grocery", 449, 5),
        ("turmeric", "Turmeric Powder", "spices", 189, 5),
        ("ghee", "Desi Cow Ghee", "grocery", 699, 5),
        ("mixer", "Kitchen Mixer", "appliances", 2500, 5),
    ]:
        session.add(Product(
            product_id=pid, merchant_id="shop", name=name, category=cat, price_inr=price,
            inventory_count=stock, delivery_sla_days_min=1, delivery_sla_days_max=2,
            merchant_rating=4.5, description=f"{name} description",
        ))
    session.commit()


def start(client, headers, product="honey", message="buy honey", **extra):
    r = client.post("/v1/transactions/intent", json={"message": message}, headers=headers)
    assert r.status_code == 200, r.text
    txn = r.json()["transaction_id"]
    r = client.post("/v1/transactions/select", json={
        "transaction_id": txn, "product_id": product, "merchant_id": "shop", **extra,
    }, headers=headers)
    assert r.status_code == 200, r.text
    return txn


def pay_link(client, headers, txn, **kw):
    return client.post("/v1/payments/payment-link", json={"transaction_id": txn},
                       headers={**headers, **kw})


def webhook(client, event, entity_type, entity, event_id=None):
    body = json.dumps({"event": event, "payload": {entity_type: {"entity": entity}}}).encode()
    headers = {"X-Razorpay-Signature": hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()}
    if event_id:
        headers["X-Razorpay-Event-Id"] = event_id
    return client.post("/v1/webhooks/razorpay", content=body, headers=headers)


def state_of(session, txn):
    session.expire_all()
    return session.exec(select(Transaction).where(Transaction.transaction_id == txn)).one().state


def stub_status(monkeypatch, status, **kw):
    monkeypatch.setattr(
        razorpay_adapter, "fetch_payment_link",
        lambda link_id: PaymentLinkResult(success=True, payment_link_id=link_id, status=status, **kw),
    )


# ── Payment lifecycle ───────────────────────────────────────────────────────

class TestVerifyPayment:
    def test_verify_before_paying_keeps_transaction_alive(self, client, session, shop, monkeypatch):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        assert pay_link(client, h, txn).status_code == 200
        stub_status(monkeypatch, PaymentStatus.CREATED)
        r = client.post(f"/v1/payments/verify/{txn}", headers=h)
        assert r.status_code == 200
        assert state_of(session, txn) == TransactionState.PAYMENT_LINK_CREATED

    def test_payment_after_early_verify_is_still_recorded(self, client, session, shop, monkeypatch):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        stub_status(monkeypatch, PaymentStatus.CREATED)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        webhook(client, "payment_link.paid", "payment_link",
                {"id": "plink", "reference_id": txn, "status": "paid", "amount_paid": 44900})
        assert state_of(session, txn) == TransactionState.RECEIPT_ISSUED

    def test_provider_outage_does_not_undo_a_completed_payment(self, client, session, shop, monkeypatch):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        stub_status(monkeypatch, PaymentStatus.PAID, amount_inr=449)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        stub_status(monkeypatch, PaymentStatus.UNKNOWN)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        assert state_of(session, txn) == TransactionState.RECEIPT_ISSUED

    def test_unknown_status_can_still_resolve_to_paid(self, client, session, shop, monkeypatch):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        stub_status(monkeypatch, PaymentStatus.UNKNOWN)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        assert state_of(session, txn) == TransactionState.PAYMENT_UNKNOWN
        stub_status(monkeypatch, PaymentStatus.PAID, amount_inr=449)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        assert state_of(session, txn) == TransactionState.RECEIPT_ISSUED

    def test_wrong_amount_is_not_accepted_as_paid(self, client, session, shop, monkeypatch):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        stub_status(monkeypatch, PaymentStatus.PAID, amount_inr=1)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        assert state_of(session, txn) != TransactionState.RECEIPT_ISSUED

    def test_paid_order_reduces_stock_exactly_once(self, client, session, shop, monkeypatch):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        stub_status(monkeypatch, PaymentStatus.PAID, amount_inr=449)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        client.post(f"/v1/payments/verify/{txn}", headers=h)
        webhook(client, "payment_link.paid", "payment_link",
                {"id": "x", "reference_id": txn, "status": "paid"})
        session.expire_all()
        stock = session.exec(select(Product).where(Product.product_id == "honey")).one().inventory_count
        assert stock == 4


class TestWebhook:
    def test_failed_attempt_does_not_kill_a_live_link(self, client, session, shop):
        """A buyer can retry on the same Razorpay link after a failed attempt."""
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        webhook(client, "payment.failed", "payment",
                {"id": "pay_1", "status": "failed", "notes": {"transaction_id": txn}})
        assert state_of(session, txn) == TransactionState.PAYMENT_LINK_CREATED
        webhook(client, "payment_link.paid", "payment_link",
                {"id": "plink", "reference_id": txn, "status": "paid"})
        assert state_of(session, txn) == TransactionState.RECEIPT_ISSUED

    def test_event_id_header_deduplicates(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        entity = {"id": "plink", "reference_id": txn, "status": "paid"}
        assert webhook(client, "payment_link.paid", "payment_link", entity, "evt_1").json().get("duplicate") is None
        entity["updated_at"] = 2  # the body differs, but it is the same delivery
        assert webhook(client, "payment_link.paid", "payment_link", entity, "evt_1").json()["duplicate"] is True


class TestCancel:
    def test_pending_transaction_can_be_cancelled(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h, "ghee")
        r = client.post(f"/v1/payments/cancel/{txn}", headers=h)
        assert r.status_code == 200, r.text
        assert state_of(session, txn) == TransactionState.CANCELLED

    def test_failed_provider_cancel_does_not_report_success(self, client, session, shop, monkeypatch):
        """The link is still payable, so the order must not be shown as cancelled."""
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        pay_link(client, h, txn)
        monkeypatch.setattr(razorpay_adapter, "cancel_payment_link", lambda link_id: False)
        stub_status(monkeypatch, PaymentStatus.CREATED)
        assert client.post(f"/v1/payments/cancel/{txn}", headers=h).status_code == 502
        assert state_of(session, txn) == TransactionState.PAYMENT_LINK_CREATED


# ── Policy ──────────────────────────────────────────────────────────────────

class TestPolicyGate:
    def test_approval_cannot_exceed_merchant_threshold(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h, "mixer")
        client.post("/v1/transactions/approve", json={"transaction_id": txn}, headers=h)
        assert pay_link(client, h, txn).status_code == 403

    def test_zero_auto_limit_means_always_ask(self, client, session, shop):
        h, uid = signup(client, "a@test.com")
        profile = session.exec(select(BuyerProfile).where(BuyerProfile.user_id == uid)).one()
        profile.per_transaction_auto_limit_inr = 0
        session.add(profile)
        session.commit()
        txn = start(client, h, "turmeric")
        assert pay_link(client, h, txn).json().get("needs_approval") is True

    def test_abandoned_carts_do_not_use_up_the_daily_limit(self, client, session, shop):
        h, uid = signup(client, "a@test.com")
        for _ in range(12):
            session.add(Transaction(buyer_id=uid, amount_inr=449, state=TransactionState.PENDING_APPROVAL))
        session.commit()
        assert pay_link(client, h, start(client, h)).status_code == 200

    def test_merchant_cannot_pay_past_the_buyers_limits(self, client, session, shop):
        h, uid = signup(client, "a@test.com")
        mh, mid = signup(client, "m@test.com", "MERCHANT_OWNER")
        session.add(MerchantUser(merchant_id="shop", user_id=mid, role=MerchantUserRole.OWNER))
        session.commit()
        assert pay_link(client, mh, start(client, h)).status_code == 403

    def test_preview_uses_the_buyers_own_limits(self, client, session, shop):
        h, uid = signup(client, "a@test.com")
        profile = session.exec(select(BuyerProfile).where(BuyerProfile.user_id == uid)).one()
        profile.blocked_merchants = json.dumps(["shop"])
        session.add(profile)
        session.commit()
        r = client.post("/v1/transactions/policy/evaluate", headers=h, json={
            "merchant_id": "shop", "product_id": "honey", "amount_inr": 449,
        })
        assert r.json()["is_denied"] is True


class TestSelection:
    def test_buyer_can_change_their_mind(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h, "honey")
        r = client.post("/v1/transactions/select", headers=h, json={
            "transaction_id": txn, "product_id": "turmeric", "merchant_id": "shop",
        })
        assert r.status_code == 200
        assert r.json()["selected"]["price_inr"] == 189

    def test_cannot_approve_before_choosing_a_product(self, client, shop):
        h, _ = signup(client, "a@test.com")
        txn = client.post("/v1/transactions/intent", json={"message": "honey"}, headers=h).json()["transaction_id"]
        r = client.post("/v1/transactions/approve", json={"transaction_id": txn}, headers=h)
        assert r.status_code == 400

    def test_requested_quantity_is_charged(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h, "turmeric", message="buy 2 turmeric powder")
        assert client.get(f"/v1/transactions/{txn}", headers=h).json()["amount_inr"] == 378


# ── Errors ──────────────────────────────────────────────────────────────────

class TestErrorEnvelope:
    def test_payment_errors_are_readable(self, client, session, shop):
        """Messages used to be a JSON document serialised inside a string."""
        h, _ = signup(client, "a@test.com")
        r = pay_link(client, h, "txn_missing")
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "NOT_FOUND"
        assert r.json()["error"]["message"] == "Transaction not found."

    def test_price_change_reports_old_and_new_price(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        txn = start(client, h)
        product = session.exec(select(Product).where(Product.product_id == "honey")).one()
        product.price_inr = 459
        session.add(product)
        session.commit()
        r = pay_link(client, h, txn)
        assert r.status_code == 409
        details = r.json()["error"]["details"]
        assert (details["original_price_inr"], details["new_price_inr"]) == (449, 459)

    def test_validation_errors_do_not_echo_passwords(self, client):
        r = client.post("/v1/auth/signup", json={"email": 5, "password": ["hunter2"]})
        assert r.status_code == 422
        assert "hunter2" not in r.text

    def test_bad_content_length_is_not_a_crash(self, client):
        r = client.post("/v1/auth/login", content=b"{}", headers={"Content-Length": "abc"})
        assert r.status_code == 400

    def test_idempotency_key_is_scoped_to_its_transaction(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        first, second = start(client, h, "honey"), start(client, h, "turmeric")
        assert pay_link(client, h, first, **{"Idempotency-Key": "k"}).status_code == 200
        r = pay_link(client, h, second, **{"Idempotency-Key": "k"})
        assert r.status_code == 422

    def test_two_buyers_may_use_the_same_idempotency_key(self, client, session, shop):
        a, _ = signup(client, "a@test.com")
        b, _ = signup(client, "b@test.com")
        assert pay_link(client, a, start(client, a), **{"Idempotency-Key": "k"}).status_code == 200
        assert pay_link(client, b, start(client, b), **{"Idempotency-Key": "k"}).status_code == 200


# ── Tenancy ─────────────────────────────────────────────────────────────────

def mcp(client, headers, name, **args):
    return client.post("/v1/mcp/tools/call", json={"name": name, "arguments": args}, headers=headers)


class TestTenancy:
    def test_mcp_audit_trail_is_private(self, client, session, shop):
        a, _ = signup(client, "a@test.com")
        b, _ = signup(client, "b@test.com")
        r = client.post("/v1/transactions/intent", json={"message": "secret honey"}, headers=a).json()
        for ref in (r["correlation_id"], r["transaction_id"]):
            leaked = mcp(client, b, "get_audit_timeline", correlation_id=ref)
            assert leaked.status_code in (403, 404) or '"total_events": 0' in leaked.text.replace("\\", "")

    def test_merchant_cannot_approve_for_a_buyer_over_mcp(self, client, session, shop):
        h, _ = signup(client, "a@test.com")
        mh, mid = signup(client, "m@test.com", "MERCHANT_OWNER")
        session.add(MerchantUser(merchant_id="shop", user_id=mid, role=MerchantUserRole.OWNER))
        session.commit()
        txn = start(client, h, "ghee")
        assert mcp(client, mh, "approve_transaction", transaction_id=txn).status_code == 403

    def test_merchant_account_can_see_its_own_purchase(self, client, session, shop):
        mh, _ = signup(client, "m@test.com", "MERCHANT_OWNER")
        txn = client.post("/v1/transactions/intent", json={"message": "honey"}, headers=mh).json()["transaction_id"]
        assert client.get(f"/v1/transactions/{txn}", headers=mh).status_code == 200

    def test_audit_list_is_not_crowded_out_by_other_users(self, client, session, shop):
        a, _ = signup(client, "a@test.com")
        client.post("/v1/transactions/intent", json={"message": "honey"}, headers=a)
        for i in range(60):
            session.add(AuditEvent(transaction_id=f"other{i}", correlation_id="z", actor="z", event_type="z"))
        session.commit()
        assert client.get("/v1/audit/", headers=a).json()["count"] >= 2


# ── Discovery and merchants ─────────────────────────────────────────────────

class TestIntent:
    @pytest.mark.parametrize("message,expected", [
        ("Buy organic honey under ₹500, deliver in 2 days", "honey"),
        ("Find turmeric powder under ₹200", "turmeric"),
        ("I need some ghee", "ghee"),
    ])
    def test_offline_parser_recommends_what_was_asked_for(self, client, shop, message, expected):
        h, _ = signup(client, "a@test.com")
        r = client.post("/v1/transactions/intent", json={"message": message}, headers=h).json()
        assert r["candidates"][0]["product_id"] == expected

    def test_unavailable_item_is_not_swapped_for_something_else(self, client, shop):
        h, _ = signup(client, "a@test.com")
        r = client.post("/v1/transactions/intent", json={"message": "buy a helicopter"}, headers=h).json()
        assert r["no_results"] is True


class TestMerchant:
    @pytest.fixture
    def owner(self, client, session, shop):
        h, uid = signup(client, "m@test.com", "MERCHANT_OWNER")
        session.add(MerchantUser(merchant_id="shop", user_id=uid, role=MerchantUserRole.OWNER))
        session.commit()
        return h

    def test_policy_change_reaches_the_manifest_immediately(self, client, owner):
        client.get("/v1/merchants/shop/arm")
        r = client.put("/v1/merchants/shop/policy", headers=owner, json={
            "max_autonomous_spend_inr": 750, "approval_threshold_inr": 2000,
        })
        assert r.status_code == 200
        arm = client.get("/v1/merchants/shop/arm").json()
        assert arm["policies"]["max_autonomous_spend_inr"] == 750

    @pytest.mark.parametrize("auto,threshold", [(-1, 500), (500, 100)])
    def test_nonsense_policy_is_rejected(self, client, owner, auto, threshold):
        r = client.put("/v1/merchants/shop/policy", headers=owner, json={
            "max_autonomous_spend_inr": auto, "approval_threshold_inr": threshold,
        })
        assert r.status_code == 422

    def test_import_rejects_bad_rows_without_touching_the_product(self, client, session, owner):
        r = client.post("/v1/merchants/import", headers=owner, json={
            "merchant_id": "shop", "merchant_name": "Shop",
            "products": [{"product_id": "honey", "name": "HACKED", "category": "x", "price_inr": -5}],
        })
        assert r.status_code == 200 and len(r.json()["errors"]) == 1
        session.expire_all()
        honey = session.exec(select(Product).where(Product.product_id == "honey")).one()
        assert (honey.name, honey.price_inr) == ("Organic Raw Honey", 449)

    def test_revenue_is_in_rupees(self, client, session, owner):
        session.add(Transaction(merchant_id="shop", amount_inr=449, state=TransactionState.RECEIPT_ISSUED))
        session.commit()
        r = client.get("/v1/analytics/shop/overview", headers=owner).json()
        assert "449" in r["revenue"]["total_30d_display"]


def test_timestamps_carry_a_timezone(client, shop):
    """Without one, browsers in India showed every time 5h30m early."""
    h, _ = signup(client, "a@test.com")
    client.post("/v1/transactions/intent", json={"message": "honey"}, headers=h)
    assert client.get("/v1/transactions/", headers=h).json()[0]["created_at"].endswith("Z")
