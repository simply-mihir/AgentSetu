"""What stores are owed, their bank account, and the platform's transfers."""
from datetime import timedelta

import pytest
from sqlmodel import select

import make_admin
from config import settings
from models.delivery import Delivery
from models.payout import Payout, PayoutAccount
from models.refund import Refund
from models.user import User, UserRole
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_features import (  # noqa: F401
    buyer,
    owner,
    paid_order,
    set_refund_authority,
)
from tests.integration.test_regressions import shop, signup  # noqa: F401
from utils.crypto import decrypt
from utils.time import utc_now


@pytest.fixture(autouse=True)
def by_hand(monkeypatch):
    """Most tests here are about transfers a person makes. Fees and automatic payouts have their own."""
    monkeypatch.setattr(settings, "automatic_payouts", False)
    monkeypatch.setattr(settings, "platform_fee_percent", 0)


STORE = "/v1/merchants/shop/payouts"
ACCOUNT = {"holder_name": "Shop Foods", "ifsc": "test0000001", "account_number": "0000 1111 2222"}


@pytest.fixture
def admin(client, session):
    headers, user_id = signup(client, "admin@platform.com")
    session.exec(select(User).where(User.user_id == user_id)).one().role = UserRole.PLATFORM_ADMIN
    session.commit()
    return headers


@pytest.fixture
def account(client, owner):  # noqa: F811
    r = client.put(f"{STORE}/account", json=ACCOUNT, headers=owner)
    assert r.status_code == 200, r.text


def sent(session, txn, days_ago=8):
    row = session.exec(select(Delivery).where(Delivery.transaction_id == txn)).one()
    row.status, row.shipped_at = "SHIPPED", utc_now() - timedelta(days=days_ago)
    session.add(row)
    session.commit()


def money(client, owner):  # noqa: F811
    data = client.get(STORE, headers=owner).json()
    return data["waiting_inr"], data["available_inr"]


def pay_out(client, admin):
    return client.post("/v1/payouts/", json={"merchant_id": "shop"}, headers=admin)


def test_money_becomes_ready_some_days_after_sending(client, session, buyer, owner):  # noqa: F811
    assert money(client, owner) == (0, 0)
    txn = paid_order(client, buyer)
    assert money(client, owner) == (449, 0)
    sent(session, txn, days_ago=settings.payout_hold_days - 1)
    assert money(client, owner) == (449, 0)
    sent(session, txn)
    assert money(client, owner) == (0, 449)


@pytest.mark.parametrize("status,amount,expected", [
    ("REQUESTED", 449, (449, 0)), ("FAILED", 449, (449, 0)), ("REJECTED", 449, (0, 449)),
    ("PROCESSED", 100, (0, 349)), ("PROCESSED", 449, (0, 0)),
])
def test_refunds_are_kept_back_or_taken_off(client, session, buyer, owner, status, amount, expected):  # noqa: F811
    txn = paid_order(client, buyer)
    sent(session, txn)
    buyer_id = session.exec(select(User.user_id).where(User.email == "buyer@shop.com")).one()
    session.add(Refund(transaction_id=txn, merchant_id="shop", buyer_id=buyer_id, amount_inr=amount, status=status))
    session.commit()
    assert money(client, owner) == expected


def test_unpaid_orders_count_for_nothing(client, session, buyer, owner):  # noqa: F811
    from tests.integration.test_regressions import pay_link, start
    pay_link(client, buyer, start(client, buyer))
    assert money(client, owner) == (0, 0)


def test_a_payout_from_start_to_finish(client, session, buyer, owner, admin, account):  # noqa: F811
    sent(session, paid_order(client, buyer))
    [store] = client.get("/v1/payouts/", headers=admin).json()["stores"]
    assert (store["available_inr"], store["has_account"], store["pending"]) == (449, True, None)
    payout = pay_out(client, admin)
    assert payout.status_code == 201 and payout.json()["amount_inr"] == 449
    assert pay_out(client, admin).status_code == 409  # one at a time
    assert money(client, owner) == (0, 0)
    [store] = client.get("/v1/payouts/", headers=admin).json()["stores"]
    assert store["pending"]["account_number"] == "000011112222" and store["pending"]["ifsc"] == "TEST0000001"

    path = f"/v1/payouts/{payout.json()['payout_id']}"
    assert client.post(f"{path}/paid", json={"reference": " "}, headers=admin).status_code == 422
    assert client.post(f"{path}/paid", json={"reference": "UTR12345"}, headers=admin).json()["status"] == "PAID"
    assert client.post(f"{path}/cancel", headers=admin).status_code == 409
    assert client.get("/v1/payouts/", headers=admin).json()["stores"] == []
    [listed] = client.get(STORE, headers=owner).json()["payouts"]
    assert listed["reference"] == "UTR12345" and "000011112222" not in str(listed)
    assert pay_out(client, admin).status_code == 409  # nothing left


def test_a_cancelled_payout_gives_the_money_back(client, session, buyer, owner, admin, account):  # noqa: F811
    sent(session, paid_order(client, buyer))
    payout_id = pay_out(client, admin).json()["payout_id"]
    assert client.post(f"/v1/payouts/{payout_id}/cancel", headers=admin).json()["status"] == "CANCELLED"
    assert money(client, owner) == (0, 449)
    assert pay_out(client, admin).status_code == 201


def test_a_refund_after_the_payout_comes_off_the_next_one(client, session, buyer, owner, admin, account):  # noqa: F811
    txn = paid_order(client, buyer)
    sent(session, txn)
    payout_id = pay_out(client, admin).json()["payout_id"]
    client.post(f"/v1/payouts/{payout_id}/paid", json={"reference": "UTR12345"}, headers=admin)
    set_refund_authority(session, "agent_allowed")
    assert client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "", "amount_inr": 149}, headers=buyer).json()["status"] == "PROCESSED"
    assert money(client, owner) == (0, -149)
    sent(session, paid_order(client, buyer, "turmeric"))
    assert pay_out(client, admin).json()["amount_inr"] == 189 - 149


def test_the_account_is_stored_unreadable(client, session, account):
    row = session.exec(select(PayoutAccount)).one()
    assert "1111" not in row.account_encrypted and decrypt(row.account_encrypted) == "000011112222" and row.last4 == "2222"


def test_a_changed_key_asks_for_the_account_again(client, session, monkeypatch, buyer, owner, admin, account):  # noqa: F811
    sent(session, paid_order(client, buyer))
    monkeypatch.setattr(settings, "encryption_key", "another")
    r = pay_out(client, admin)
    assert r.status_code == 409 and "enter it again" in r.json()["error"]["message"]
    client.put(f"{STORE}/account", json=ACCOUNT, headers=owner)
    assert pay_out(client, admin).status_code == 201


def test_no_payout_without_an_account_and_no_new_account_during_one(client, session, buyer, owner, admin):  # noqa: F811
    sent(session, paid_order(client, buyer))
    assert pay_out(client, admin).status_code == 409
    client.put(f"{STORE}/account", json=ACCOUNT, headers=owner)
    pay_out(client, admin)
    assert client.put(f"{STORE}/account", json=ACCOUNT, headers=owner).status_code == 409
    assert len(session.exec(select(Payout)).all()) == 1


def test_who_may_do_what(client, buyer, owner, admin):  # noqa: F811
    assert client.put(f"{STORE}/account", json=ACCOUNT, headers=admin).status_code == 403
    assert client.put(f"{STORE}/account", json=ACCOUNT, headers=buyer).status_code == 403
    assert client.get(STORE, headers=buyer).status_code == 403
    for headers in (buyer, owner):
        assert client.get("/v1/payouts/", headers=headers).status_code == 403
        assert client.post("/v1/payouts/", json={"merchant_id": "shop"}, headers=headers).status_code == 403
        assert client.post("/v1/payouts/x/paid", json={"reference": "UTR12345"}, headers=headers).status_code == 403
        assert client.post("/v1/payouts/x/cancel", headers=headers).status_code == 403
    assert client.post("/v1/payouts/x/cancel", headers=admin).status_code == 404


@pytest.mark.parametrize("field,value", [
    ("ifsc", "TEST1000001"), ("ifsc", "short"), ("account_number", "12345678"), ("account_number", "1" * 19),
    ("account_number", "12345678x"), ("holder_name", " "),
])
def test_bad_accounts_are_refused(client, owner, field, value):  # noqa: F811
    assert client.put(f"{STORE}/account", json={**ACCOUNT, field: value}, headers=owner).status_code == 422


def test_emails(client, session, buyer, owner, admin, outbox):  # noqa: F811
    for user in session.exec(select(User)).all():
        user.email_verified = True
    session.commit()
    outbox.clear()
    client.put(f"{STORE}/account", json=ACCOUNT, headers=owner)
    [mail] = outbox
    assert mail["To"] == "owner@shop.com" and "2222" in text(mail) and "1111" not in text(mail)
    sent(session, paid_order(client, buyer))
    payout_id = pay_out(client, admin).json()["payout_id"]
    outbox.clear()
    client.post(f"/v1/payouts/{payout_id}/paid", json={"reference": "UTR12345"}, headers=admin)
    [mail] = outbox
    assert "₹449" in mail["Subject"] and "UTR12345" in text(mail)


def test_make_admin(client, session, buyer):  # noqa: F811
    assert make_admin.make_admin(session, " BUYER@shop.com ")
    assert client.get("/v1/payouts/", headers=buyer).status_code == 200
    assert not make_admin.make_admin(session, "nobody@shop.com")
