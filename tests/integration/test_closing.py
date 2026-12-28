"""Closing a store for good."""
from datetime import timedelta

import pytest
from sqlmodel import select

from models.closed_store import ClosedStore
from models.delivery import Delivery, DeliveryStatus
from models.merchant import Merchant, Product
from models.merchant_user import MerchantUser
from models.payout import PayoutAccount
from models.refund import Refund, RefundStatus
from models.user import User, UserRole
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_images import upload
from tests.integration.test_payouts import ACCOUNT, admin, by_hand  # noqa: F401
from tests.integration.test_regressions import pay_link, shop, signup, start  # noqa: F401
from utils.time import utc_now

pytestmark = pytest.mark.usefixtures("shop")
PASSWORD = "TestPass123!"


def close(client, headers, password=PASSWORD):
    return client.post("/v1/merchants/shop/close", headers=headers, json={"password": password})


def problems(client, headers):
    return client.get("/v1/merchants/shop/closing", headers=headers).json()["problems"]


def arrived(session, txn, days_ago):
    delivery = session.exec(select(Delivery).where(Delivery.transaction_id == txn)).one()
    delivery.status = DeliveryStatus.DELIVERED
    delivery.shipped_at = delivery.delivered_at = utc_now() - timedelta(days=days_ago)
    session.add(delivery)
    session.commit()


def pay_out(client, admin):  # noqa: F811
    payout = client.post("/v1/payouts/", json={"merchant_id": "shop"}, headers=admin).json()["payout_id"]
    return lambda: client.post(f"/v1/payouts/{payout}/paid", json={"reference": "UTR12345"}, headers=admin)


@pytest.fixture
def settled(client, session, buyer, owner, admin):  # noqa: F811
    """An order from long ago whose money was paid out."""
    txn = paid_order(client, buyer)
    arrived(session, txn, 60)
    client.put("/v1/merchants/shop/payouts/account", json=ACCOUNT, headers=owner)
    assert pay_out(client, admin)().status_code == 200
    return txn


def test_each_problem_in_turn(client, session, buyer, owner, admin):  # noqa: F811
    assert problems(client, owner) == []
    txn = start(client, buyer)
    assert problems(client, owner) == []  # only chosen: nobody waits for anything
    pay_link(client, buyer, txn)
    assert "open orders: Organic Raw Honey." in problems(client, owner)[0]
    refused = close(client, owner)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "STORE_IN_USE"
    assert len(refused.json()["error"]["details"]["problems"]) == 1
    client.post(f"/v1/payments/simulate/{txn}", json={"outcome": "paid"}, headers=buyer)
    assert len(problems(client, owner)) == 2  # not sent, not paid out
    arrived(session, txn, 1)
    assert "return products until" in problems(client, owner)[0]
    arrived(session, txn, 60)
    assert problems(client, owner) == ["₹449 still has to be paid out to you."]
    client.put("/v1/merchants/shop/payouts/account", json=ACCOUNT, headers=owner)
    finish = pay_out(client, admin)
    assert problems(client, owner) == ["A payout to you is on its way."]
    finish()
    assert problems(client, owner) == []
    assert session.exec(select(Merchant)).one().is_active  # refusing changed nothing


def test_what_is_removed_and_what_stays(client, session, settled, buyer, owner, admin):  # noqa: F811
    picture = upload(client, owner).json()["url"]
    client.put("/v1/basket/shop/ghee", json={"quantity": 1}, headers=buyer)
    client.put("/v1/wishlist/shop/ghee", headers=buyer)
    assert close(client, owner, "Wrong123!").status_code == 400
    assert close(client, owner).status_code == 200

    for table in (Product, MerchantUser, PayoutAccount):
        assert not session.exec(select(table)).all()
    assert client.get(picture[picture.index("/v1/"):]).status_code == 404
    assert client.get("/v1/merchants/").json()["merchants"] == []
    assert client.get("/v1/merchants/mine", headers=owner).json()["merchants"] == []
    assert client.get("/v1/wishlist", headers=buyer).json()["items"] == []
    assert client.get(f"/v1/payments/receipt/{settled}", headers=buyer).json()["receipt"]["state"] == "RECEIPT_ISSUED"
    assert client.get(f"/v1/reviews/orders/{settled}", headers=buyer).status_code == 200
    assert client.get("/v1/merchants/shop/payouts", headers=admin).json()["payouts"][0]["status"] == "PAID"
    assert session.exec(select(ClosedStore)).one().merchant_id == "shop"


def test_nobody_can_open_it_again(client, session, owner, admin):  # noqa: F811
    assert close(client, owner).status_code == 200
    assert close(client, owner).status_code == 403
    assert close(client, admin).status_code == 409
    again = {"merchant_id": "shop", "merchant_name": "Mine now", "products": []}
    assert client.post("/v1/merchants/import", json=again, headers=owner).status_code == 403
    assert client.post("/v1/merchants/import", json=again, headers=admin).status_code == 409
    assert client.patch("/v1/merchants/shop", json={"is_active": True}, headers=admin).status_code == 409


def test_only_the_owner(client, session, owner, buyer):  # noqa: F811
    helper, user_id = signup(client, "helper@shop.com", "MERCHANT_ADMIN")
    session.add(MerchantUser(merchant_id="shop", user_id=user_id, role="ADMIN"))
    session.commit()
    for headers in (buyer, helper):
        assert close(client, headers).status_code == 403
        assert client.get("/v1/merchants/shop/closing", headers=headers).status_code == 403


def test_the_owner_can_then_delete_the_account(client, owner):  # noqa: F811
    delete = lambda: client.post("/v1/auth/delete-account", json={"password": PASSWORD}, headers=owner)  # noqa: E731
    assert delete().json()["error"]["code"] == "OWNS_STORE"
    close(client, owner)
    assert delete().status_code == 200


def test_the_platform_decides_later_refunds(client, session, settled, buyer, owner, admin, outbox):  # noqa: F811
    merchant = session.exec(select(Merchant)).one()
    merchant.refund_authority = "agent_allowed"
    for user in session.exec(select(User)).all():
        user.email_verified = True
    session.commit()
    outbox.clear()
    close(client, owner)
    assert [m["Subject"] for m in outbox] == ["Shop is closed"]
    outbox.clear()
    refund = client.post("/v1/refunds/", json={"transaction_id": settled, "reason": "It broke"}, headers=buyer)
    assert refund.json()["status"] == "REQUESTED", refund.text
    admins = {u.email for u in session.exec(select(User).where(User.role == UserRole.PLATFORM_ADMIN)).all()}
    assert {m["To"] for m in outbox} == admins and "It broke" in text(outbox[0])


def test_money_owed_to_the_platform_stops_it(client, session, settled, buyer, owner):  # noqa: F811
    user_id = session.exec(select(User.user_id).where(User.email == "buyer@shop.com")).one()
    session.add(Refund(transaction_id=settled, merchant_id="shop", buyer_id=user_id, amount_inr=100, reason="", status=RefundStatus.PROCESSED))
    session.commit()
    assert problems(client, owner) == ["₹100 was refunded after it was paid out to you. Please contact support to settle it."]
