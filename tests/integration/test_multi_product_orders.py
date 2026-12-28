"""Orders for several products of one store, and the basket they come from."""
import json

import pytest
from sqlmodel import select

from models.merchant import Merchant, Product
from models.transaction import Transaction
from tests.integration.test_features import buyer, owner, set_refund_authority, simulate  # noqa: F401
from tests.integration.test_regressions import shop, signup, start  # noqa: F401

pytestmark = pytest.mark.usefixtures("shop")
SOME = [("honey", 1), ("turmeric", 2)]  # 449 + 2 × 189 = 827, above the automatic limit


def order(client, headers, items, merchant_id="shop"):
    return client.post("/v1/transactions/", headers=headers, json={
        "merchant_id": merchant_id, "items": [{"product_id": p, "quantity": q} for p, q in items]})


def link(client, headers, txn):
    return client.post("/v1/payments/payment-link", json={"transaction_id": txn}, headers=headers)


def approve(client, headers, txn):
    r = client.post("/v1/transactions/approve", json={"transaction_id": txn}, headers=headers)
    assert r.status_code == 200, r.text


def paid(client, headers, items=SOME):
    txn = order(client, headers, items).json()["transaction_id"]
    approve(client, headers, txn)
    assert link(client, headers, txn).status_code == 200
    simulate(client, headers, txn)
    return txn


def product(session, product_id):
    session.expire_all()
    return session.exec(select(Product).where(Product.product_id == product_id, Product.merchant_id == "shop")).one()


def stock(session):
    return {p: product(session, p).inventory_count for p, _ in SOME}


def test_an_order_for_two_products_is_paid_as_one(client, session, buyer):  # noqa: F811
    before = stock(session)
    r = order(client, buyer, SOME)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["amount_inr"] == 827 and body["policy"]["needs_approval"]
    assert [(i["product_id"], i["quantity"], i["unit_price_inr"]) for i in body["items"]] == [("honey", 1, 449), ("turmeric", 2, 189)]
    txn = body["transaction_id"]
    assert link(client, buyer, txn).json()["needs_approval"] is True
    approve(client, buyer, txn)
    first = link(client, buyer, txn).json()
    assert link(client, buyer, txn).json()["payment_link_id"] == first["payment_link_id"]
    simulate(client, buyer, txn)
    assert stock(session) == {"honey": before["honey"] - 1, "turmeric": before["turmeric"] - 2}

    receipt = client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["receipt"]
    assert [(i["product_id"], i["quantity"]) for i in receipt["line_items"]] == SOME
    assert sum(i["quantity"] * i["unit_price_inr"] for i in receipt["line_items"]) == receipt["total_amount_inr"] == 827
    listed = client.get("/v1/transactions/", headers=buyer).json()[0]
    assert listed["product_name"].endswith("and 1 more") and len(listed["items"]) == 2 and listed["quantity"] == 1
    assert "2 × " in client.get("/v1/transactions/export.csv", headers=buyer).text


def test_a_refund_puts_every_product_back(client, session, buyer):  # noqa: F811
    before = stock(session)
    txn = paid(client, buyer)
    set_refund_authority(session, "agent_allowed")
    r = client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "no longer needed"}, headers=buyer)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "PROCESSED", r.text
    assert stock(session) == before


def test_one_product_without_returns_makes_the_store_decide(client, session, buyer):  # noqa: F811
    txn = paid(client, buyer)
    set_refund_authority(session, "agent_allowed")
    turmeric = product(session, "turmeric")
    turmeric.return_policy = "no_returns"
    session.commit()
    r = client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "no longer needed"}, headers=buyer)
    assert r.json()["status"] == "REQUESTED"


def test_the_policy_covers_the_whole_order(client, session, buyer):  # noqa: F811
    r = order(client, buyer, [("honey", 2), ("ghee", 1)])  # 1597, over the approval limit
    assert r.status_code == 403 and r.json()["error"]["code"] == "POLICY_BLOCKED"
    turmeric = product(session, "turmeric")
    turmeric.inventory_count = 1
    session.commit()
    r = order(client, buyer, SOME)
    assert r.status_code == 403 and r.json()["error"]["details"]["reason_codes"] == ["INSUFFICIENT_STOCK"]
    assert product(session, "turmeric").name in r.json()["error"]["message"]
    category = product(session, "turmeric").category
    limits = client.get("/v1/buyers/me/policy", headers=buyer).json()
    r = client.put("/v1/buyers/me/policy", json={**limits, "blocked_categories": [category]}, headers=buyer)
    assert r.status_code == 200, r.text
    assert order(client, buyer, [("honey", 1), ("turmeric", 1)]).status_code == 403
    # Orders that were refused leave nothing behind.
    assert client.get("/v1/transactions/", headers=buyer).json() == []


def test_prices_that_change_but_add_up_the_same_need_a_new_approval(client, session, buyer):  # noqa: F811
    txn = order(client, buyer, [("honey", 1), ("turmeric", 1)]).json()["transaction_id"]
    approve(client, buyer, txn)
    honey, turmeric = product(session, "honey"), product(session, "turmeric")
    honey.price_inr, turmeric.price_inr = honey.price_inr + 10, turmeric.price_inr - 10
    session.commit()
    r = link(client, buyer, txn)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PRICE_CHANGED"
    items = client.get(f"/v1/transactions/{txn}", headers=buyer).json()["items"]
    assert [i["unit_price_inr"] for i in items] == [459, 179]
    assert link(client, buyer, txn).json()["needs_approval"] is True


def test_stock_that_runs_out_before_paying_stops_the_order(client, session, buyer):  # noqa: F811
    txn = order(client, buyer, SOME).json()["transaction_id"]
    approve(client, buyer, txn)
    product(session, "turmeric").inventory_count = 1
    session.commit()
    r = link(client, buyer, txn)
    assert r.status_code == 409 and r.json()["error"]["details"]["product_id"] == "turmeric"


def test_order_again_repeats_every_product(client, buyer):  # noqa: F811
    txn = paid(client, buyer)
    again = client.post(f"/v1/transactions/{txn}/reorder", headers=buyer).json()
    assert again["amount_inr"] == 827 and [(i["product_id"], i["quantity"]) for i in again["items"]] == SOME


def test_choosing_one_product_later_replaces_the_others(client, buyer):  # noqa: F811
    txn = order(client, buyer, SOME).json()["transaction_id"]
    r = client.post("/v1/transactions/select", headers=buyer, json={
        "transaction_id": txn, "merchant_id": "shop", "product_id": "honey", "quantity": 1})
    assert r.json()["amount_inr"] == 449
    assert [i["product_id"] for i in client.get(f"/v1/transactions/{txn}", headers=buyer).json()["items"]] == ["honey"]


@pytest.mark.parametrize("items", [[], [("honey", 1), ("honey", 2)], [("honey", 0)], [("honey", 101)], [(f"p{i}", 1) for i in range(21)]])
def test_bad_lists_are_refused(client, buyer, items):  # noqa: F811
    assert order(client, buyer, items).status_code == 422


def test_unknown_products_are_named(client, buyer):  # noqa: F811
    r = order(client, buyer, [("honey", 1), ("nothing", 1)])
    assert r.status_code == 404 and r.json()["error"]["details"]["product_ids"] == ["nothing"]
    assert order(client, buyer, [("honey", 1), ("x", 1)], "nowhere").status_code == 404


def test_sales_are_counted_per_product(client, buyer, owner):  # noqa: F811
    paid(client, buyer)
    top = client.get("/v1/analytics/shop/timeseries", headers=owner).json()["top_products"]
    assert [p["revenue_inr"] for p in top] == [449, 378]


def test_orders_from_before_order_lines_still_work(client, session, buyer):  # noqa: F811
    me = client.get("/v1/auth/me", headers=buyer).json()["user_id"]
    session.add(Transaction(transaction_id="old", buyer_id=me, merchant_id="shop", merchant_name="Shop", product_id="turmeric",
                            product_name="Turmeric", amount_inr=378, state="PENDING_APPROVAL",
                            parsed_constraints=json.dumps({"selected_quantity": 2})))
    session.commit()
    before = stock(session)
    assert client.get("/v1/transactions/old", headers=buyer).json()["items"] == [
        {"product_id": "turmeric", "name": "Turmeric", "quantity": 2, "unit_price_inr": 189}]
    client.put("/v1/delivery/old/address", headers=buyer, json={
        "recipient_name": "Asha Rao", "phone": "9876543210", "line1": "12 Lake Road", "line2": "", "city": "Bengaluru",
        "state": "Karnataka", "postal_code": "560001"})
    r = link(client, buyer, "old")
    assert r.status_code == 200, r.text
    simulate(client, buyer, "old")
    assert stock(session)["turmeric"] == before["turmeric"] - 2


class TestBasket:
    def put(self, client, headers, product_id, quantity=1, **extra):
        return client.put(f"/v1/basket/shop/{product_id}", json={"quantity": quantity, **extra}, headers=headers)

    def test_fill_change_and_order(self, client, buyer):  # noqa: F811
        self.put(client, buyer, "honey")
        self.put(client, buyer, "turmeric", 1)
        basket = self.put(client, buyer, "turmeric", 1, add=True).json()
        assert basket["count"] == 2 and basket["stores"][0]["total_inr"] == 827
        r = client.post("/v1/basket/shop/checkout", headers=buyer)
        assert r.status_code == 200 and r.json()["amount_inr"] == 827, r.text
        assert client.get("/v1/basket", headers=buyer).json() == {"stores": [], "count": 0}
        assert client.post("/v1/basket/shop/checkout", headers=buyer).status_code == 400  # the second click

    def test_a_refused_order_keeps_the_basket(self, client, session, buyer):  # noqa: F811
        self.put(client, buyer, "mixer", 1)
        assert client.post("/v1/basket/shop/checkout", headers=buyer).status_code == 403
        assert client.get("/v1/basket", headers=buyer).json()["count"] == 1
        product(session, "mixer").inventory_count = 0
        session.commit()
        assert client.get("/v1/basket", headers=buyer).json()["stores"][0]["items"][0]["problem"] == "Out of stock"
        assert client.post("/v1/basket/shop/checkout", headers=buyer).status_code == 409

    def test_products_and_stores_that_are_gone_are_shown(self, client, session, buyer):  # noqa: F811
        self.put(client, buyer, "honey")
        session.exec(select(Merchant).where(Merchant.merchant_id == "shop")).one().is_active = False
        session.commit()
        assert "closed" in client.get("/v1/basket", headers=buyer).json()["stores"][0]["items"][0]["problem"]
        session.delete(product(session, "honey"))
        session.commit()
        assert client.get("/v1/basket", headers=buyer).json()["stores"][0]["items"][0]["problem"] == "No longer on sale"
        assert client.delete("/v1/basket/shop/honey", headers=buyer).json()["count"] == 0

    def test_baskets_are_private_and_go_with_the_account(self, client, buyer):  # noqa: F811
        self.put(client, buyer, "honey")
        assert client.get("/v1/basket", headers=signup(client, "other@example.com")[0]).json()["count"] == 0
        assert client.get("/v1/basket").status_code == 401
        r = client.post("/v1/auth/delete-account", json={"password": "TestPass123!"}, headers=buyer)
        assert r.status_code == 200, r.text

    def test_bad_requests(self, client, buyer):  # noqa: F811
        assert self.put(client, buyer, "nothing").status_code == 404
        assert self.put(client, buyer, "honey", 0).status_code == 422
        for _ in range(3):
            basket = self.put(client, buyer, "honey", 50, add=True).json()
        assert basket["stores"][0]["items"][0]["quantity"] == 100


def test_an_agent_orders_several_products_within_its_limits(client, buyer):  # noqa: F811
    def key(limit):
        r = client.post("/v1/agents/keys", headers=buyer, json={
            "name": "Helper", "password": "TestPass123!", "max_order_inr": limit, "daily_limit_inr": 2000, "can_approve": True})
        assert r.status_code in (200, 201), r.text
        return {"Authorization": f"Bearer {r.json()['key']}"}

    def call(headers, **arguments):
        r = client.post("/v1/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "create_order", "arguments": arguments}})
        return json.loads(r.json()["result"]["content"][0]["text"])

    items = [{"product_id": "honey"}, {"product_id": "turmeric", "quantity": 2}]
    helper = key(1000)
    made = call(helper, merchant_id="shop", items=items)
    assert made["amount_inr"] == 827 and len(made["items"]) == 2
    assert client.get("/v1/transactions/", headers=buyer).json()[0]["agent_name"] == "Helper"
    assert "POLICY_BLOCKED" in json.dumps(call(key(500), merchant_id="shop", items=items))
    for bad in ("honey", [], [{"quantity": 1}], [1], items + items):
        assert "VALIDATION_ERROR" in json.dumps(call(helper, merchant_id="shop", items=bad)), bad
