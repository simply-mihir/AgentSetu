"""Delivery fees and discount codes: what an order costs, and when it must be approved again."""
import json
from datetime import timedelta

import pytest
from sqlmodel import select

from models.charges import DiscountCode
from tests.integration.test_features import buyer, owner, simulate  # noqa: F401
from tests.integration.test_multi_product_orders import approve, link, order
from tests.integration.test_regressions import shop, signup  # noqa: F401
from utils.time import to_ist, utc_now

PRICING = "/v1/merchants/shop/pricing"
HONEY = [("honey", 1)]  # 449


@pytest.fixture
def fee(client, owner):  # noqa: F811
    r = client.put(f"{PRICING}/delivery", json={"delivery_fee_inr": 40, "free_delivery_from_inr": 600}, headers=owner)
    assert r.status_code == 200, r.text


@pytest.fixture
def code(client, owner):  # noqa: F811
    def save(name="SAVE10", **fields):
        r = client.put(f"{PRICING}/discounts/{name}", json=fields or {"percent": 10}, headers=owner)
        assert r.status_code == 200, r.text
        return r.json()
    return save


def buy(client, headers, code=None, items=HONEY):
    return client.post("/v1/transactions/", headers=headers, json={
        "merchant_id": "shop", "items": [{"product_id": p, "quantity": q} for p, q in items], "discount_code": code})


def pay(client, headers, code=None, items=HONEY):
    r = buy(client, headers, code, items)
    assert r.status_code == 200, r.text
    txn = r.json()["transaction_id"]
    approve(client, headers, txn)
    r = link(client, headers, txn)
    assert r.status_code == 200, r.text
    return txn


def test_the_fee_is_added_and_dropped_for_large_orders(client, buyer, fee):  # noqa: F811
    small = order(client, buyer, HONEY).json()
    assert small["amount_inr"] == 489
    assert small["charges"] == {"items_inr": 449, "delivery_inr": 40, "discount_inr": 0, "discount_code": None}
    assert order(client, buyer, [("honey", 1), ("turmeric", 1)]).json()["amount_inr"] == 638


def test_the_fee_counts_towards_the_limits(client, buyer, owner):  # noqa: F811
    client.put(f"{PRICING}/delivery", json={"delivery_fee_inr": 60}, headers=owner)
    assert order(client, buyer, HONEY).json()["policy"]["needs_approval"]  # 449 alone would be automatic
    preview = client.post("/v1/transactions/policy/evaluate", headers=buyer, json={
        "merchant_id": "shop", "product_id": "honey", "amount_inr": 449}).json()
    assert preview["needs_approval"] and preview["delivery_inr"] == 60


def test_a_new_fee_needs_a_new_approval(client, buyer, owner):  # noqa: F811
    txn = order(client, buyer, HONEY).json()["transaction_id"]
    client.put(f"{PRICING}/delivery", json={"delivery_fee_inr": 30}, headers=owner)
    r = link(client, buyer, txn)
    assert r.status_code == 409 and r.json()["error"]["details"]["new_price_inr"] == 479
    assert link(client, buyer, txn).json()["amount_inr"] == 479


def test_the_receipt_adds_up(client, buyer, fee, code):  # noqa: F811
    code()
    txn = pay(client, buyer, " save10 ")
    simulate(client, buyer, txn)
    receipt = client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["receipt"]
    assert receipt["charges"] == {"items_inr": 449, "delivery_inr": 40, "discount_inr": 44, "discount_code": "SAVE10"}
    assert receipt["total_amount_inr"] == 445


@pytest.mark.parametrize("fields,discount", [
    ({"amount_inr": 100}, 100), ({"percent": 50, "max_discount_inr": 75}, 75),
    ({"percent": 100}, 448), ({"amount_inr": 5000}, 448),  # ₹1 is the least that can be paid
])
def test_kinds_of_discount(client, buyer, code, fields, discount):  # noqa: F811
    code(**fields)
    charged = buy(client, buyer, "SAVE10").json()
    assert charged["charges"]["discount_inr"] == discount and charged["amount_inr"] == 449 - discount


def test_a_free_order_still_pays_for_delivery(client, buyer, fee, code):  # noqa: F811
    code(percent=100)
    assert buy(client, buyer, "SAVE10").json()["amount_inr"] == 40


def test_codes_that_do_not_count(client, buyer, code):  # noqa: F811
    today = to_ist(utc_now()).date()
    code("BIG", percent=10, min_order_inr=450)
    code("OLD", percent=10, last_day=str(today - timedelta(days=1)))
    code("TODAY", percent=10, last_day=str(today))
    for name, words in [("BIG", "at least ₹450"), ("OLD", "expired"), ("WHAT", "does not exist")]:
        r = buy(client, buyer, name)
        assert r.status_code == 400 and r.json()["error"]["code"] == "DISCOUNT_INVALID" and words in r.json()["error"]["message"]
    assert buy(client, buyer, "TODAY").status_code == 200


def test_a_code_with_one_use(client, buyer, code):  # noqa: F811
    other = signup(client, "second@shop.com")[0]
    code(percent=10, max_uses=1)
    first, second = pay(client, buyer, "SAVE10"), buy(client, other, "SAVE10")
    assert second.status_code == 400 and "used up" in second.json()["error"]["message"]
    client.post(f"/v1/payments/cancel/{first}", headers=buyer)
    assert buy(client, other, "SAVE10").status_code == 200  # the cancelled order gave it back


def test_a_code_that_was_used_up_while_waiting(client, buyer, code):  # noqa: F811
    code(percent=10, max_uses=1)
    waiting = buy(client, buyer, "SAVE10").json()["transaction_id"]
    pay(client, buyer, "SAVE10")
    r = link(client, buyer, waiting)
    assert r.status_code == 409 and "used up" in r.json()["error"]["message"]
    after = client.get(f"/v1/transactions/{waiting}", headers=buyer).json()
    assert after["amount_inr"] == 449 and after["charges"]["discount_code"] is None


def test_once_per_buyer(client, buyer, code):  # noqa: F811
    code(percent=10, once_per_buyer=True)
    pay(client, buyer, "SAVE10")
    assert "once per buyer" in buy(client, buyer, "SAVE10").json()["error"]["message"]
    assert buy(client, signup(client, "second@shop.com")[0], "SAVE10").status_code == 200


def test_only_managers_change_prices(client, buyer, owner, code):  # noqa: F811
    code()
    assert client.get(PRICING, headers=buyer).status_code == 403
    assert client.put(f"{PRICING}/delivery", json={"delivery_fee_inr": 1}, headers=buyer).status_code == 403
    assert client.put(f"{PRICING}/discounts/ABC", json={"percent": 99}, headers=buyer).status_code == 403
    assert client.delete(f"{PRICING}/discounts/SAVE10", headers=buyer).status_code == 403
    assert client.delete(f"{PRICING}/discounts/save10", headers=owner).json()["discounts"] == []


@pytest.mark.parametrize("name,fields", [
    ("X", {"percent": 10}), ("A B", {"percent": 10}), ("ABC", {}), ("ABC", {"percent": 10, "amount_inr": 5}), ("ABC", {"percent": 101}),
    ("ABC", {"amount_inr": 5, "max_discount_inr": 2}), ("ABC", {"percent": 5, "last_day": "2026-02-31"}), ("ABC", {"percent": 5, "max_uses": 0}),
])
def test_bad_codes_are_refused(client, owner, name, fields):  # noqa: F811
    assert client.put(f"{PRICING}/discounts/{name}", json=fields, headers=owner).status_code == 422


def test_saving_a_code_again_changes_it(client, session, code):
    code(percent=10, max_uses=5)
    assert [d["amount_inr"] for d in code(amount_inr=20)["discounts"]] == [20]
    saved = session.exec(select(DiscountCode)).one()
    assert saved.percent is None and saved.max_uses is None


def test_agents_and_search_see_the_fee_and_use_codes(client, buyer, fee, code):  # noqa: F811
    code()
    policies = client.get("/v1/merchants/shop/arm").json()["policies"]
    assert (policies["delivery_fee_inr"], policies["free_delivery_from_inr"]) == (40, 600)
    assert client.get("/v1/discover/?keyword=honey").json()["results"][0]["delivery_fee_inr"] == 40
    r = client.post("/v1/mcp", headers=buyer, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "create_order", "arguments": {"merchant_id": "shop", "items": [{"product_id": "honey"}], "discount_code": "save10"}}})
    assert json.loads(r.json()["result"]["content"][0]["text"])["amount_inr"] == 445


def test_the_basket_shows_the_fee_and_takes_a_code(client, buyer, fee, code):  # noqa: F811
    code()
    store = client.put("/v1/basket/shop/honey", json={}, headers=buyer).json()["stores"][0]
    assert (store["items_inr"], store["delivery_inr"], store["total_inr"]) == (449, 40, 489)
    assert client.post("/v1/basket/shop/checkout", json={"discount_code": "nope"}, headers=buyer).status_code == 400
    assert client.get("/v1/basket", headers=buyer).json()["count"] == 1
    assert client.post("/v1/basket/shop/checkout", json={"discount_code": "save10"}, headers=buyer).json()["amount_inr"] == 445


def test_order_again_leaves_the_code_out(client, buyer, code):  # noqa: F811
    code()
    txn = pay(client, buyer, "SAVE10")
    simulate(client, buyer, txn)
    assert client.post(f"/v1/transactions/{txn}/reorder", headers=buyer).json()["amount_inr"] == 449
