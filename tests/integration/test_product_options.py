"""Sizes and colours: grouping, search, buying one of them, and the merchant's side."""
import pytest

from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop, signup, start  # noqa: F401

PRODUCTS = "/v1/merchants/shop/products"


def shirt(client, owner, product_id, size, colour="Red", **changes):  # noqa: F811
    body = {"product_id": product_id, "name": "Cotton Shirt", "category": "clothing", "price_inr": 400,
            "inventory_count": 3, "group_id": "shirt", "options": {"Size": size, "Colour": colour}, **changes}
    return client.put(f"{PRODUCTS}/{product_id}", json=body, headers=owner)


@pytest.fixture
def shirts(client, owner):  # noqa: F811
    for args in [("s-red", "Small"), ("l-red", "Large"), ("l-blue", "Large", "Blue")]:
        r = shirt(client, owner, *args, **({"price_inr": 450} if args[0] == "l-blue" else {}))
        assert r.status_code == 200, r.text


def find(client, headers, message):
    r = client.post("/v1/transactions/intent", json={"message": message}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_buyers_see_one_product_with_its_choices(client, buyer, shirts):  # noqa: F811
    found = find(client, buyer, "cotton shirt")
    assert found["total_found"] == len(found["candidates"]) == 1
    assert [v["product_id"] for v in found["candidates"][0]["variants"]] == ["s-red", "l-red", "l-blue"]
    # The words of the request pick the choice that is shown first.
    assert find(client, buyer, "blue cotton shirt")["candidates"][0]["product_id"] == "l-blue"


def test_choices_that_are_not_on_sale_are_left_out(client, buyer, owner, shirts):  # noqa: F811
    assert shirt(client, owner, "s-red", "Small", inventory_count=0).status_code == 200
    assert shirt(client, owner, "l-red", "Large", availability=False).status_code == 200
    assert [v["product_id"] for v in find(client, buyer, "cotton shirt")["candidates"][0]["variants"]] == ["l-blue"]


def test_buying_a_size_takes_it_from_that_sizes_stock(client, buyer, shirts):  # noqa: F811
    txn = paid_order(client, buyer, "l-blue")
    order = client.get(f"/v1/transactions/{txn}", headers=buyer).json()
    assert (order["product_name"], order["amount_inr"]) == ("Cotton Shirt (Large, Blue)", 450)
    receipt = client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["receipt"]
    assert receipt["line_items"][0]["name"] == "Cotton Shirt (Large, Blue)"
    stock = {p["product_id"]: p["inventory_count"] for p in client.get("/v1/merchants/shop").json()["products"]}
    assert (stock["l-blue"], stock["l-red"], stock["s-red"]) == (2, 3, 3)


def test_agents_see_the_groups(client, shirts):
    arm = {p["product_id"]: p for p in client.get("/v1/merchants/shop/arm").json()["products"]}
    assert arm["l-blue"]["group_id"] == "shirt" and arm["l-blue"]["options"] == {"Size": "Large", "Colour": "Blue"}
    assert arm["honey"]["group_id"] is None and arm["honey"]["options"] == {}
    found = client.get("/v1/discover/?keyword=blue").json()["results"]
    assert [p["product_id"] for p in found] == ["l-blue"]


@pytest.mark.parametrize("changes", [
    {"options": {}}, {"group_id": None}, {"options": {"Size": " "}}, {"options": {"Size, x": "M"}},
    {"options": {"Size": "x" * 41}}, {"options": {str(i): "a" for i in range(6)}}, {"group_id": "a b"},
    {"options": {"Size": "Large", "Colour": "Blue"}},  # taken by l-blue
])
def test_bad_options_are_refused(client, owner, shirts, changes):  # noqa: F811
    assert shirt(client, owner, "new", "Medium", **changes).status_code == 422
    assert "new" not in [p["product_id"] for p in client.get("/v1/merchants/shop").json()["products"]]


def test_an_edit_that_leaves_options_out_keeps_them(client, owner, shirts):  # noqa: F811
    body = {"product_id": "s-red", "name": "Linen Shirt", "category": "clothing", "price_inr": 500}
    saved = client.put(f"{PRODUCTS}/s-red", json=body, headers=owner).json()
    assert (saved["name"], saved["options"]) == ("Linen Shirt", {"Size": "Small", "Colour": "Red"})
    saved = client.put(f"{PRODUCTS}/s-red", json={**body, "group_id": None, "options": {}}, headers=owner).json()
    assert (saved["group_id"], saved["options"]) == (None, {})


def test_a_removed_product_leaves_no_options_behind(client, owner, shirts):  # noqa: F811
    assert client.delete(f"{PRODUCTS}/l-blue", headers=owner).status_code == 200
    body = {"product_id": "l-blue", "name": "Lamp", "category": "home", "price_inr": 500}
    assert client.put(f"{PRODUCTS}/l-blue", json=body, headers=owner).json()["group_id"] is None


def test_import_saves_good_rows_and_lists_bad_ones(client, owner):  # noqa: F811
    row = {"name": "Mug", "category": "home", "price_inr": 100, "group_id": "mug"}
    r = client.post("/v1/merchants/import", headers=owner, json={"merchant_id": "shop", "merchant_name": "Shop", "products": [
        {**row, "product_id": "m1", "options": {"Colour": "Red"}}, {**row, "product_id": "m2", "options": {"Colour": "Red"}},
        {**row, "product_id": "m3"}, {**row, "product_id": "m4", "options": {"Colour": "Blue"}},
    ]}).json()
    assert r["products_imported"] == 2 and [e["product_id"] for e in r["errors"]] == ["m2", "m3"]


def test_the_same_group_name_in_two_stores_is_two_groups(client, buyer, shirts):  # noqa: F811
    other = signup(client, "other@shop.com", "MERCHANT_OWNER")[0]
    r = client.post("/v1/merchants/import", headers=other, json={"merchant_id": "rival", "merchant_name": "Rival", "products": [
        {"product_id": "l-red", "name": "Cotton Shirt", "category": "clothing", "price_inr": 420,
         "group_id": "shirt", "options": {"Size": "Large"}}]})
    assert r.json()["success"]
    found = find(client, buyer, "cotton shirt")
    assert found["total_found"] == 2
    assert {c["merchant_id"]: len(c["variants"]) for c in found["candidates"]} == {"shop": 3, "rival": 1}
