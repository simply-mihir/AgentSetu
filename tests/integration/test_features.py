"""Tests for refunds, quantities, buyer limits, catalog management, MCP and exports."""
import json

import pytest
from sqlmodel import select

from config import settings
from models.delivery import Delivery
from models.merchant import Merchant, Product
from models.merchant_user import MerchantUser, MerchantUserRole
from models.refund import Refund
from payments.razorpay_adapter import RefundResult, razorpay_adapter
from tests.integration.test_regressions import mcp, pay_link, shop, signup, start, webhook  # noqa: F401


@pytest.fixture
def buyer(client):
    return signup(client, "buyer@shop.com")[0]


@pytest.fixture
def owner(client, session, shop):  # noqa: F811
    headers, user_id = signup(client, "owner@shop.com", "MERCHANT_OWNER")
    session.add(MerchantUser(merchant_id="shop", user_id=user_id, role=MerchantUserRole.OWNER))
    session.commit()
    return headers


def simulate(client, headers, txn, outcome="paid"):
    return client.post(f"/v1/payments/simulate/{txn}", json={"outcome": outcome}, headers=headers)


def paid_order(client, headers, product="honey", **kw):
    txn = start(client, headers, product, **kw)
    assert pay_link(client, headers, txn).json()["payment_link_url"]
    assert simulate(client, headers, txn).json()["state"] == "RECEIPT_ISSUED"
    return txn


def set_refund_authority(session, value):
    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == "shop")).one()
    merchant.refund_authority = value
    session.add(merchant)
    session.commit()


# ── Simulated payments ──────────────────────────────────────────────────────

class TestSimulator:
    def test_full_purchase_without_any_keys(self, client, buyer, shop):  # noqa: F811
        txn = paid_order(client, buyer)
        receipt = client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["receipt"]
        assert receipt["state"] == "RECEIPT_ISSUED"
        assert receipt["payment"]["payment_id"].startswith("pay_sim_")

    def test_failed_attempt_can_be_retried_on_the_same_link(self, client, buyer, shop):  # noqa: F811
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        assert simulate(client, buyer, txn, "failed").json()["state"] == "PAYMENT_LINK_CREATED"
        assert simulate(client, buyer, txn, "paid").json()["state"] == "RECEIPT_ISSUED"

    def test_expired_link_proposes_recovery(self, client, buyer, shop):  # noqa: F811
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        assert simulate(client, buyer, txn, "expired").json()["state"] == "RECOVERY_PROPOSED"
        assert simulate(client, buyer, txn, "paid").status_code == 409

    @pytest.mark.parametrize("field,value", [("app_mode", "sandbox"), ("razorpay_key_id", "rzp_test_real")])
    def test_unavailable_outside_a_keyless_demo(self, client, buyer, shop, monkeypatch, field, value):  # noqa: F811
        """Otherwise anyone could mark their own order as paid."""
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        monkeypatch.setattr(settings, field, value)
        assert simulate(client, buyer, txn).status_code == 404

    def test_only_the_buyer_can_simulate(self, client, buyer, owner):
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
        assert simulate(client, owner, txn).status_code == 403


# ── Quantity and reordering ─────────────────────────────────────────────────

class TestQuantity:
    def test_flows_through_to_receipt_and_stock(self, client, session, buyer, shop):  # noqa: F811
        txn = paid_order(client, buyer, "turmeric", quantity=2)
        receipt = client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["receipt"]
        line = receipt["line_items"][0]
        assert (line["quantity"], line["unit_price_inr"], receipt["total_amount_inr"]) == (2, 189, 378)
        session.expire_all()
        assert session.exec(select(Product).where(Product.product_id == "turmeric")).one().inventory_count == 3

    def test_total_is_what_the_policy_checks(self, client, buyer, shop):  # noqa: F811
        txn = start(client, buyer, "honey", quantity=2)  # ₹898, above the ₹500 auto limit
        assert pay_link(client, buyer, txn).json()["needs_approval"] is True

    def test_cannot_buy_more_than_is_in_stock(self, client, buyer, shop):  # noqa: F811
        assert pay_link(client, buyer, start(client, buyer, "turmeric", quantity=6)).status_code == 409

    def test_changing_quantity_voids_the_approval(self, client, buyer, shop):  # noqa: F811
        txn = start(client, buyer, "ghee")
        client.post("/v1/transactions/approve", json={"transaction_id": txn}, headers=buyer)
        client.post("/v1/transactions/select", headers=buyer, json={
            "transaction_id": txn, "merchant_id": "shop", "product_id": "ghee", "quantity": 2,
        })
        assert pay_link(client, buyer, txn).json()["needs_approval"] is True

    def test_reorder_creates_a_separate_order(self, client, buyer, shop):  # noqa: F811
        txn = paid_order(client, buyer, "turmeric", quantity=2)
        again = client.post(f"/v1/transactions/{txn}/reorder", headers=buyer).json()
        assert again["transaction_id"] != txn
        assert (again["amount_inr"], again["state"]) == (378, "PENDING_APPROVAL")


# ── Refunds ─────────────────────────────────────────────────────────────────

class TestRefunds:
    def request(self, client, headers, txn):
        return client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "damaged"}, headers=headers)

    def test_waits_for_the_merchant_by_default(self, client, buyer, owner):
        refund = self.request(client, buyer, paid_order(client, buyer)).json()
        assert refund["status"] == "REQUESTED"
        url = f"/v1/refunds/{refund['refund_id']}"
        assert client.post(f"{url}/approve", json={}, headers=buyer).status_code == 403
        assert client.post(f"{url}/approve", json={}, headers=owner).json()["status"] == "PROCESSED"
        assert client.post(f"{url}/approve", json={}, headers=owner).status_code == 409

    def test_merchant_can_decline(self, client, buyer, owner):
        txn = paid_order(client, buyer)
        refund = self.request(client, buyer, txn).json()
        r = client.post(f"/v1/refunds/{refund['refund_id']}/reject", json={"note": "opened"}, headers=owner).json()
        assert (r["status"], r["decision_note"]) == ("REJECTED", "opened")
        assert self.request(client, buyer, txn).status_code == 409

    def test_automatic_when_the_merchant_allows_it(self, client, session, buyer, owner):
        set_refund_authority(session, "agent_allowed")
        assert self.request(client, buyer, paid_order(client, buyer)).json()["status"] == "PROCESSED"

    def test_not_automatic_after_the_return_window(self, client, session, buyer, owner):
        from datetime import timedelta
        set_refund_authority(session, "agent_allowed")
        txn = paid_order(client, buyer)
        client.post(f"/v1/delivery/{txn}/ship", json={}, headers=owner)
        client.post(f"/v1/delivery/{txn}/delivered", headers=buyer)
        delivery = session.exec(select(Delivery)).one()
        delivery.delivered_at -= timedelta(days=8)
        session.add(delivery)
        session.commit()
        assert self.request(client, buyer, txn).json()["status"] == "REQUESTED"

    def test_unpaid_and_foreign_orders_are_refused(self, client, buyer, owner):
        assert self.request(client, buyer, start(client, buyer)).status_code == 400
        assert self.request(client, owner, paid_order(client, buyer)).status_code == 403

    def test_provider_failure_can_be_retried(self, client, session, buyer, owner, monkeypatch):
        refund = self.request(client, buyer, paid_order(client, buyer)).json()
        url = f"/v1/refunds/{refund['refund_id']}/approve"
        with monkeypatch.context() as m:
            m.setattr(razorpay_adapter, "refund_payment", lambda *a: RefundResult(success=False, error="down"))
            assert client.post(url, json={}, headers=owner).status_code == 502
        assert client.post(url, json={}, headers=owner).json()["status"] == "PROCESSED"

    def test_provider_webhook_updates_the_refund(self, client, session, buyer, owner):
        set_refund_authority(session, "agent_allowed")
        refund = self.request(client, buyer, paid_order(client, buyer)).json()
        webhook(client, "refund.failed", "refund", {"id": refund["provider_refund_id"], "status": "failed"})
        session.expire_all()
        assert session.exec(select(Refund)).one().status == "FAILED"

    def test_revenue_shows_the_net_amount(self, client, session, buyer, owner):
        set_refund_authority(session, "agent_allowed")
        paid_order(client, buyer, "turmeric")
        self.request(client, buyer, paid_order(client, buyer, "honey"))
        revenue = client.get("/v1/analytics/shop/overview", headers=owner).json()["revenue"]
        assert (revenue["total_30d_inr"], revenue["refunded_30d_inr"], revenue["net_30d_inr"]) == (638, 449, 189)


# ── Buyer limits and account ────────────────────────────────────────────────

class TestBuyerPolicy:
    def test_update_applies_to_the_next_purchase(self, client, buyer, shop):  # noqa: F811
        body = {"per_transaction_auto_limit_inr": 100, "approval_threshold_inr": 300, "daily_limit_inr": 5000}
        assert client.put("/v1/buyers/me/policy", json=body, headers=buyer).status_code == 200
        assert pay_link(client, buyer, start(client, buyer, "turmeric")).json()["needs_approval"] is True
        assert pay_link(client, buyer, start(client, buyer, "honey")).status_code == 403

    def test_reports_todays_spending(self, client, buyer, shop):  # noqa: F811
        paid_order(client, buyer)
        policy = client.get("/v1/buyers/me/policy", headers=buyer).json()
        assert (policy["spent_today_inr"], policy["remaining_today_inr"]) == (449, 4551)

    def test_rejects_contradictory_limits(self, client, buyer):
        body = {"per_transaction_auto_limit_inr": 500, "approval_threshold_inr": 100, "daily_limit_inr": 5000}
        assert client.put("/v1/buyers/me/policy", json=body, headers=buyer).status_code == 422


class TestAccount:
    def test_change_password(self, client, buyer):
        url, new = "/v1/auth/change-password", "NewPass456!"
        assert client.post(url, headers=buyer, json={"current_password": "wrong", "new_password": new}).status_code == 400
        assert client.post(url, headers=buyer, json={"current_password": "TestPass123!", "new_password": new}).status_code == 200
        login = {"email": "buyer@shop.com", "password": "TestPass123!"}
        assert client.post("/v1/auth/login", json=login).status_code == 401
        assert client.post("/v1/auth/login", json={**login, "password": new}).status_code == 200

    def test_change_password_signs_out_other_devices(self, client, buyer):
        other = client.post("/v1/auth/login", json={"email": "buyer@shop.com", "password": "TestPass123!"}).json()
        client.post("/v1/auth/change-password", headers=buyer,
                    json={"current_password": "TestPass123!", "new_password": "NewPass456!"})
        assert client.post("/v1/auth/refresh", json={"refresh_token": other["refresh_token"]}).status_code == 401

    def test_demo_session_only_in_demo_mode(self, client, shop, monkeypatch):  # noqa: F811
        token = client.post("/v1/auth/demo").json()["access_token"]
        paid_order(client, {"Authorization": f"Bearer {token}"})
        monkeypatch.setattr(settings, "app_mode", "production")
        assert client.post("/v1/auth/demo").status_code == 404

    def test_invalid_email_is_rejected(self, client):
        assert client.post("/v1/auth/signup", json={"email": "nope", "password": "TestPass123!"}).status_code == 422


# ── Merchant catalog ────────────────────────────────────────────────────────

class TestCatalog:
    product = {"product_id": "tea", "name": "Assam Tea", "category": "grocery", "price_inr": 250}

    def test_add_edit_and_remove(self, client, owner):
        url = "/v1/merchants/shop/products/tea"
        assert client.put(url, json={**self.product, "inventory_count": 7}, headers=owner).status_code == 200
        # Fields left out of an update keep their value.
        assert client.put(url, json={**self.product, "price_inr": 260}, headers=owner).json()["inventory_count"] == 7
        assert client.get("/v1/discover/?keyword=assam").json()["results"][0]["price_inr"] == 260
        assert client.delete(url, headers=owner).status_code == 200
        assert client.get("/v1/discover/?keyword=assam").json()["total"] == 0

    def test_only_managers_can_edit(self, client, buyer, owner):
        url = "/v1/merchants/shop/products/honey"
        assert client.put(url, json={**self.product, "product_id": "honey"}, headers=buyer).status_code == 403
        assert client.delete(url, headers=buyer).status_code == 403

    def test_merchants_cannot_rate_themselves(self, client, owner):
        r = client.put("/v1/merchants/shop/products/tea", json={**self.product, "merchant_rating": 5}, headers=owner)
        assert r.json()["merchant_rating"] == 4.0

    @pytest.mark.parametrize("bad", [
        {"price_inr": 0}, {"price_inr": 9.5}, {"inventory_count": -1}, {"delivery_sla_days": [5, 1]},
        {"image_url": "javascript:alert(1)"}, {"name": "  "},
    ])
    def test_invalid_products_are_rejected(self, client, owner, bad):
        r = client.put("/v1/merchants/shop/products/tea", json={**self.product, **bad}, headers=owner)
        assert r.status_code == 422

    def test_paused_store_disappears_from_discovery(self, client, owner):
        client.patch("/v1/merchants/shop", json={"is_active": False}, headers=owner)
        assert client.get("/v1/discover/").json()["total"] == 0

    def test_reimport_keeps_the_policy(self, client, owner):
        client.post("/v1/merchants/import", headers=owner, json={
            "merchant_id": "shop", "merchant_name": "Shop", "products": [self.product],
        })
        assert client.get("/v1/merchants/shop").json()["approval_threshold_inr"] == 1500

    def test_mine_lists_only_my_stores(self, client, session, owner):
        session.add(Merchant(merchant_id="other", name="Other"))
        session.commit()
        stores = client.get("/v1/merchants/mine", headers=owner).json()["merchants"]
        assert [(s["merchant_id"], s["product_count"]) for s in stores] == [("shop", 4)]

    def test_timeseries_totals(self, client, buyer, owner):
        paid_order(client, buyer)
        data = client.get("/v1/analytics/shop/timeseries?days=7", headers=owner).json()
        assert len(data["series"]) == 7
        assert data["series"][-1] | {"date": ""} == {"date": "", "orders": 1, "paid": 1, "revenue_inr": 449}
        assert data["top_products"][0]["name"] == "Organic Raw Honey"


# ── Lists and exports ───────────────────────────────────────────────────────

class TestTransactionList:
    def test_filters_and_total(self, client, buyer, shop):  # noqa: F811
        paid_order(client, buyer)
        start(client, buyer, "ghee")
        r = client.get("/v1/transactions/?limit=1", headers=buyer)
        assert (len(r.json()), r.headers["X-Total-Count"]) == (1, "2")
        r = client.get("/v1/transactions/?state=RECEIPT_ISSUED&q=HONEY", headers=buyer).json()
        assert [t["product_name"] for t in r] == ["Organic Raw Honey"]

    def test_merchant_sees_sales_and_purchases_separately(self, client, buyer, owner):
        paid_order(client, buyer)
        client.post("/v1/transactions/intent", json={"message": "ghee"}, headers=owner)
        assert len(client.get("/v1/transactions/?scope=sales", headers=owner).json()) == 1
        purchases = client.get("/v1/transactions/?scope=purchases", headers=owner).json()
        assert [t["buyer_intent"] for t in purchases] == ["ghee"]

    def test_csv_is_safe_to_open_in_a_spreadsheet(self, client, session, buyer, shop):  # noqa: F811
        honey = session.exec(select(Product).where(Product.product_id == "honey")).one()
        honey.name = "=HYPERLINK(1)"
        session.add(honey)
        session.commit()
        start(client, buyer)
        r = client.get("/v1/transactions/export.csv", headers=buyer)
        assert r.headers["content-type"].startswith("text/csv")
        assert "'=HYPERLINK(1)" in r.text


# ── MCP ─────────────────────────────────────────────────────────────────────

class TestMcpProtocol:
    def rpc(self, client, method, params=None, headers=None, **extra):
        return client.post("/v1/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}, **extra,
        })

    def call(self, client, headers, name, **arguments):
        result = self.rpc(client, "tools/call", {"name": name, "arguments": arguments}, headers).json()["result"]
        return result["isError"], json.loads(result["content"][0]["text"])

    def test_handshake(self, client):
        result = self.rpc(client, "initialize", {"protocolVersion": "2025-03-26"}).json()["result"]
        assert result["protocolVersion"] == "2025-03-26"
        assert "tools" in result["capabilities"]
        notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        assert client.post("/v1/mcp", json=notification).status_code == 202
        assert len(self.rpc(client, "tools/list").json()["result"]["tools"]) == 16

    def test_agent_completes_a_purchase(self, client, buyer, shop):  # noqa: F811
        _, intent = self.call(client, buyer, "process_purchase_intent", message="desi ghee")
        txn, top = intent["transaction_id"], intent["candidates"][0]
        self.call(client, buyer, "select_product", transaction_id=txn,
                  product_id=top["product_id"], merchant_id=top["merchant_id"])
        _, gate = self.call(client, buyer, "create_payment_link", transaction_id=txn)
        assert gate["needs_approval"] is True
        self.call(client, buyer, "approve_transaction", transaction_id=txn)
        _, link = self.call(client, buyer, "create_payment_link", transaction_id=txn)
        assert link["payment_link_url"]
        simulate(client, buyer, txn)
        _, verified = self.call(client, buyer, "verify_payment", transaction_id=txn)
        assert verified["receipt_available"] is True
        _, receipt = self.call(client, buyer, "get_receipt", transaction_id=txn)
        assert receipt["receipt"]["total_amount_inr"] == 699

    def test_errors_are_readable_by_the_model(self, client, buyer):
        failed, body = self.call(client, buyer, "get_transaction", transaction_id="nope")
        assert failed and body["code"] == "NOT_FOUND"
        failed, body = self.call(client, None, "list_transactions")
        assert failed and body["code"] == "AUTH_REQUIRED"

    def test_protocol_errors(self, client):
        assert self.rpc(client, "nope").json()["error"]["code"] == -32601
        assert self.rpc(client, "tools/call", {"name": "nope"}).json()["error"]["code"] == -32602
        assert client.post("/v1/mcp", content=b"{").json()["error"]["code"] == -32700
        assert client.post("/v1/mcp", json=[]).json()["error"]["code"] == -32600

    def test_arm_tool_returns_real_json(self, client, shop):  # noqa: F811
        arm = json.loads(mcp(client, None, "get_merchant_arm", merchant_id="shop").json()["content"][0]["text"])
        assert arm["merchant"]["id"] == "shop"

    def test_wrong_argument_types_are_a_client_error(self, client, shop):  # noqa: F811
        assert mcp(client, None, "discover_products", max_price="cheap").status_code == 422


def test_server_errors_are_wrapped_and_visible_to_the_browser(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("secret detail")
    monkeypatch.setattr("routes.discovery.search_products", boom)
    r = client.get("/v1/discover/", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "SERVER_ERROR"
    assert "secret" not in r.text
    assert r.headers["access-control-allow-origin"] == "*"


def test_validation_messages_are_readable(client, session, demo_merchant):
    """Our own rules read as sentences; built-in ones name the field, without the word 'body'."""
    from ai.orchestrator import BuyerOrchestrator
    response = client.post("/v1/auth/signup", json={"email": "nope", "password": "TestPass123!", "display_name": "N"})
    assert response.json()["error"]["message"] == "Enter a valid email address"
    response = client.post("/v1/auth/login", json={"email": "a@example.com"})
    assert response.json()["error"]["message"] == "password: Field required"

    product = {"name": "Turmeric", "merchant_name": "Kart", "price_inr": 189}
    assert "₹189, so 2 cost ₹378" in BuyerOrchestrator._explain([product], {"quantity": 2}, product)
