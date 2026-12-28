"""Reviews, the ratings they lead to, and saved products."""
import pytest
from sqlmodel import select

from models.delivery import Delivery
from models.merchant import Product
from models.review import ProductRating, Review, WishlistItem
from models.user import User, UserRole
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop, signup  # noqa: F401

pytestmark = pytest.mark.usefixtures("shop")
HONEY = "/v1/reviews/products/shop/honey"


def arrived(session, txn, status="DELIVERED"):
    session.exec(select(Delivery).where(Delivery.transaction_id == txn)).one().status = status
    session.commit()


@pytest.fixture
def received(client, session, buyer):  # noqa: F811
    txn = paid_order(client, buyer)
    arrived(session, txn)
    return txn


def write(client, headers, rating=5, comment="Tasty", path=HONEY):
    return client.put(path, json={"rating": rating, "comment": comment}, headers=headers)


def honey(client):
    return next(p for p in client.get("/v1/discover/?keyword=honey").json()["results"] if p["product_id"] == "honey")


def test_a_review_shows_in_search(client, session, buyer, received):  # noqa: F811
    assert (honey(client)["review_count"], honey(client)["review_average"]) == (0, None)
    review = write(client, buyer).json()
    assert review["rating"] == 5 and review["author"]
    found = honey(client)
    assert (found["review_count"], found["review_average"], found["merchant_rating"]) == (1, 5.0, 4.17)  # (4×5 + 5) / 6
    page = client.get(HONEY).json()  # no sign-in needed
    assert page["review_count"] == 1 and page["reviews"][0]["comment"] == "Tasty"
    assert "user_id" not in str(page) and "@" not in str(page)


def test_changing_a_review_keeps_one(client, session, buyer, received):  # noqa: F811
    write(client, buyer)
    changed = write(client, buyer, 1, "Changed my mind").json()
    assert changed["edited"] and len(session.exec(select(Review)).all()) == 1
    assert honey(client)["review_average"] == 1.0


def test_deleting_it_brings_the_first_rating_back(client, buyer, received):  # noqa: F811
    review_id = write(client, buyer, 1).json()["review_id"]
    assert client.delete(f"/v1/reviews/{review_id}", headers=buyer).status_code == 200
    assert (honey(client)["review_count"], honey(client)["merchant_rating"]) == (0, 4.0)


@pytest.mark.parametrize("status", ["PENDING", "SHIPPED"])
def test_only_products_that_arrived(client, session, buyer, status):  # noqa: F811
    assert write(client, buyer).status_code == 403
    txn = paid_order(client, buyer)
    arrived(session, txn, status)
    assert write(client, buyer).status_code == 403
    assert client.get(f"/v1/reviews/orders/{txn}", headers=buyer).json() == {"items": []}


def test_only_what_was_in_the_order(client, buyer, received):  # noqa: F811
    assert write(client, buyer, path="/v1/reviews/products/shop/turmeric").status_code == 403
    assert write(client, buyer, path="/v1/reviews/products/shop/nothing").status_code == 404


def test_a_store_cannot_review_itself(client, session, owner):  # noqa: F811
    txn = paid_order(client, owner)
    arrived(session, txn)
    assert write(client, owner).status_code == 403
    assert client.get(f"/v1/reviews/orders/{txn}", headers=owner).json() == {"items": []}


def test_sizes_share_their_reviews(client, owner, buyer, received):  # noqa: F811
    for product_id, size in [("honey", "Small"), ("honey-l", "Large")]:
        r = client.put(f"/v1/merchants/shop/products/{product_id}", headers=owner, json={
            "product_id": product_id, "name": "Honey", "category": "grocery", "price_inr": 449, "inventory_count": 5,
            "group_id": "honey", "options": {"Size": size}})
        assert r.status_code == 200, r.text
    write(client, buyer, 3)
    results = client.get("/v1/discover/?keyword=honey").json()["results"]
    assert {p["product_id"]: p["review_count"] for p in results} == {"honey": 1, "honey-l": 1}
    assert client.get("/v1/reviews/products/shop/honey-l").json()["review_count"] == 1


def test_the_order_lists_what_to_review(client, buyer, owner, received):  # noqa: F811
    path = f"/v1/reviews/orders/{received}"
    [item] = client.get(path, headers=buyer).json()["items"]
    assert item["product_id"] == "honey" and item["review"] is None
    write(client, buyer)
    assert client.get(path, headers=buyer).json()["items"][0]["review"]["comment"] == "Tasty"
    assert client.get(path, headers=owner).json() == {"items": []}


def test_the_store_answers(client, buyer, owner, received):  # noqa: F811
    review_id = write(client, buyer).json()["review_id"]
    path = f"/v1/reviews/{review_id}/reply"
    assert client.put(path, json={"reply": "Thanks"}, headers=buyer).status_code == 403
    assert client.put(path, json={"reply": "Thanks"}, headers=owner).json()["reply"] == "Thanks"
    listed = client.get("/v1/reviews/stores/shop", headers=owner).json()
    assert listed["review_count"] == 1 and listed["reviews"][0]["product_name"]
    assert client.get("/v1/reviews/stores/shop", headers=buyer).status_code == 403


def test_who_may_delete(client, session, buyer, owner, received):  # noqa: F811
    path = f"/v1/reviews/{write(client, buyer).json()['review_id']}"
    assert client.delete(path, headers=owner).status_code == 403  # a store cannot remove criticism
    admin, user_id = signup(client, "admin@platform.com")
    session.exec(select(User).where(User.user_id == user_id)).one().role = UserRole.PLATFORM_ADMIN
    session.commit()
    assert client.delete(path, headers=admin).status_code == 200
    assert client.delete(path, headers=admin).status_code == 404


@pytest.mark.parametrize("body", [{"rating": 0}, {"rating": 6}, {"rating": 5, "comment": "x" * 1001}, {}])
def test_bad_reviews_are_refused(client, buyer, received, body):  # noqa: F811
    assert client.put(HONEY, json=body, headers=buyer).status_code == 422


def test_a_deleted_account_leaves_only_stars(client, session, buyer, received):  # noqa: F811
    write(client, buyer)
    client.put("/v1/wishlist/shop/honey", headers=buyer)
    assert client.post("/v1/auth/delete-account", json={"password": "TestPass123!"}, headers=buyer).status_code == 200
    [review] = client.get(HONEY).json()["reviews"]
    assert (review["rating"], review["comment"], review["author"]) == (5, "", "A customer")
    assert session.exec(select(WishlistItem)).all() == []


def test_the_wishlist(client, session, buyer, owner):  # noqa: F811
    path = "/v1/wishlist/shop/honey"
    for _ in range(2):  # saving twice keeps one
        [item] = client.put(path, headers=buyer).json()["items"]
    assert (item["price_inr"], item["saved_price_inr"], item["problem"]) == (449, 449, None)
    product = session.exec(select(Product).where(Product.product_id == "honey")).one()
    product.price_inr, product.inventory_count = 400, 0
    session.commit()
    [item] = client.get("/v1/wishlist", headers=buyer).json()["items"]
    assert (item["price_inr"], item["saved_price_inr"], item["problem"]) == (400, 449, "Out of stock")
    client.delete("/v1/merchants/shop/products/honey", headers=owner)
    assert client.get("/v1/wishlist", headers=buyer).json()["items"][0]["problem"] == "No longer on sale"
    assert client.get("/v1/wishlist", headers=owner).json() == {"items": []}
    assert client.delete(path, headers=buyer).json() == {"items": []}
    assert client.put("/v1/wishlist/shop/nothing", headers=buyer).status_code == 404
    assert client.get("/v1/wishlist").status_code == 401


def test_the_rating_is_in_the_manifest(client, session, buyer, owner, received):  # noqa: F811
    write(client, buyer, 4)
    assert session.exec(select(ProductRating)).one().average == 4
    client.patch("/v1/merchants/shop", json={"description": "x"}, headers=owner)  # writes a new manifest
    product = next(p for p in client.get("/v1/merchants/shop/arm").json()["products"] if p["product_id"] == "honey")
    assert (product["review_count"], product["review_average"]) == (1, 4.0)
