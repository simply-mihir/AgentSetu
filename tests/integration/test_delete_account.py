"""Deleting an account, and handing a store over so that its owner can."""
import pytest
from sqlmodel import SQLModel, select

from config import settings
from models.delivery import Delivery
from models.merchant_user import MerchantUser
from models.transaction import Transaction
from models.user import BuyerProfile, User
from services import mailer
from tests.integration.test_features import buyer, owner, paid_order, set_refund_authority, simulate  # noqa: F401
from tests.integration.test_regressions import pay_link, shop, signup, start  # noqa: F401
from tests.integration.test_team import TEAM, invite, join, staff  # noqa: F401

PASSWORD = "TestPass123!"
ADDRESS = {"recipient_name": "Zubin Quillfeather", "phone": "9876501234", "line1": "77 Marigold Lane",
           "city": "Udupi", "state": "Karnataka", "postal_code": "576101"}


def delete(client, headers, password=PASSWORD):
    return client.post("/v1/auth/delete-account", json={"password": password}, headers=headers)


def deliver(client, owner, headers, txn):  # noqa: F811
    shipped = client.post(f"/v1/delivery/{txn}/ship", headers=owner, json={"carrier": "Post", "tracking_number": "TRK778899"})
    assert shipped.status_code == 200
    assert client.post(f"/v1/delivery/{txn}/delivered", headers=headers).status_code == 200


def everything(session) -> str:
    """Every value in every table."""
    session.expire_all()
    return "\n".join(str(tuple(row)) for table in SQLModel.metadata.sorted_tables for row in session.execute(table.select()))


def test_no_trace_of_the_person_is_left_but_the_store_keeps_its_records(client, session, owner, caplog):  # noqa: F811
    headers = client.post("/v1/auth/signup", json={
        "email": "zubin.q@example.com", "password": PASSWORD, "display_name": "Zubin Q"}).json()
    user_id, headers = headers["user_id"], {"Authorization": f"Bearer {headers['access_token']}"}
    txn = start(client, headers, message="buy 2 honey for grandma Philomena", quantity=2)
    assert client.put(f"/v1/delivery/{txn}/address", headers=headers, json=ADDRESS).status_code == 200
    link = pay_link(client, headers, txn).json()
    if not link.get("payment_link_url"):
        assert client.post("/v1/transactions/approve", headers=headers, json={"transaction_id": txn}).status_code == 200
        assert pay_link(client, headers, txn).json()["payment_link_url"]
    assert simulate(client, headers, txn).json()["state"] == "RECEIPT_ISSUED"
    deliver(client, owner, headers, txn)
    refund = client.post("/v1/refunds/", headers=headers, json={"transaction_id": txn, "reason": "Philomena is allergic"}).json()
    assert client.post(f"/v1/refunds/{refund['refund_id']}/approve", headers=owner, json={}).status_code == 200

    personal = ["zubin", "quillfeather", "9876501234", "marigold", "udupi", "576101", "philomena", "trk778899"]
    assert all(word in everything(session).lower() for word in personal)  # the search below can find them
    assert delete(client, headers).json() == {"success": True}
    left = everything(session).lower()
    assert [word for word in personal if word in left] == []
    assert [word for word in personal if word in caplog.text.lower()] == []  # nor in the server log

    sale = client.get(f"/v1/transactions/{txn}", headers=owner).json()
    assert (sale["amount_inr"], sale["state"]) == (898, "RECEIPT_ISSUED")
    receipt = client.get(f"/v1/payments/receipt/{txn}", headers=owner).json()["receipt"]
    assert (receipt["transaction_id"], receipt["line_items"][0]["quantity"]) == (txn, 2)
    assert session.exec(select(Transaction).where(Transaction.transaction_id == txn)).one().buyer_id == user_id


def test_the_session_ends_and_the_address_is_free_again(client, session):
    account = client.post("/v1/auth/signup", json={"email": "gone@example.com", "password": PASSWORD}).json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    assert delete(client, headers).status_code == 200
    assert client.get("/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/v1/auth/refresh", json={"refresh_token": account["refresh_token"]}).status_code == 401
    assert client.post("/v1/auth/login", json={"email": "gone@example.com", "password": PASSWORD}).status_code == 401
    old = session.exec(select(User).where(User.user_id == account["user_id"])).one()
    assert client.post("/v1/auth/login", json={"email": old.email, "password": ""}).status_code == 401
    assert signup(client, "gone@example.com")[1] != account["user_id"]


def test_a_wrong_password_changes_nothing(client, buyer):  # noqa: F811
    assert delete(client, buyer, "Wrong123!").status_code == 400
    assert client.get("/v1/auth/me", headers=buyer).json()["email"] == "buyer@shop.com"
    assert client.post("/v1/auth/delete-account", json={"password": PASSWORD}).status_code == 401


@pytest.mark.parametrize("stage", ["link open", "not sent", "on its way", "refund waiting"])
def test_refused_while_an_order_is_open(client, session, buyer, owner, stage):  # noqa: F811
    if stage == "link open":
        txn = start(client, buyer)
        pay_link(client, buyer, txn)
    else:
        txn = paid_order(client, buyer)
    if stage == "on its way":
        client.post(f"/v1/delivery/{txn}/ship", json={}, headers=owner)
    if stage == "refund waiting":
        deliver(client, owner, buyer, txn)
        assert client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "broken"}, headers=buyer).json()["status"] == "REQUESTED"
    before = everything(session)
    answer = delete(client, buyer)
    assert (answer.status_code, answer.json()["error"]["code"]) == (409, "OPEN_ORDERS")
    assert "Organic Raw Honey" in answer.json()["error"]["message"]
    assert everything(session) == before


@pytest.mark.parametrize("ending", ["cancelled", "never paid", "refunded before sending"])
def test_finished_orders_do_not_stand_in_the_way(client, session, buyer, owner, ending):  # noqa: F811
    if ending == "refunded before sending":
        set_refund_authority(session, "agent_allowed")
        txn = paid_order(client, buyer)
        assert client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "x"}, headers=buyer).json()["status"] == "PROCESSED"
    else:
        txn = start(client, buyer)
        if ending == "cancelled":
            pay_link(client, buyer, txn)
            assert client.post(f"/v1/payments/cancel/{txn}", headers=buyer).status_code == 200
    assert delete(client, buyer).status_code == 200


def test_nothing_can_be_bought_with_a_deleted_account(client, session, buyer):  # noqa: F811
    """A purchase that passed the sign-in check just before the deletion meets a limit of 0."""
    user_id = client.get("/v1/auth/me", headers=buyer).json()["user_id"]
    delete(client, buyer)
    profile = session.exec(select(BuyerProfile).where(BuyerProfile.user_id == user_id)).one()
    assert (profile.daily_limit_inr, profile.approval_threshold_inr, profile.per_transaction_auto_limit_inr) == (0, 0, 0)


def test_other_people_keep_their_data(client, session, buyer, owner):  # noqa: F811
    other = signup(client, "other@shop.com")[0]
    txn = paid_order(client, other)
    assert delete(client, buyer).status_code == 200
    kept = session.exec(select(Delivery).where(Delivery.transaction_id == txn)).one()
    assert kept.line1 and kept.phone
    assert client.get(f"/v1/transactions/{txn}", headers=other).json()["buyer_intent"] == "buy honey"


def test_the_last_email_goes_to_the_old_address(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "email_file_dir", str(tmp_path))
    sent = []
    monkeypatch.setattr(mailer, "deliver", sent.append)
    monkeypatch.setattr(mailer._pool, "submit", lambda send, message: send(message))
    headers = signup(client, "bye@example.com")[0]
    sent.clear()
    assert delete(client, headers).status_code == 200
    assert [(m["To"], m["Subject"]) for m in sent] == [("bye@example.com", "Your AgentSetu account was deleted")]


# ── Stores ──────────────────────────────────────────────────────────────────

def test_an_owner_hands_the_store_over_and_then_leaves(client, session, owner, staff):  # noqa: F811
    headers, user_id = staff
    refused = delete(client, owner)
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "OWNS_STORE")
    assert client.post(f"{TEAM}/{user_id}/make-owner", headers=owner).status_code == 200

    roles = {m["user_id"]: m["role"] for m in client.get(TEAM, headers=headers).json()["members"]}
    assert sorted(roles.values()) == ["ADMIN", "OWNER"] and roles[user_id] == "OWNER"
    assert client.get("/v1/auth/me", headers=headers).json()["role"] == "MERCHANT_OWNER"
    assert client.post(f"{TEAM}/invites", json={"role": "ADMIN"}, headers=owner).status_code == 403
    assert client.post(f"{TEAM}/invites", json={"role": "ADMIN"}, headers=headers).status_code == 200

    assert delete(client, owner).status_code == 200
    [last] = client.get(TEAM, headers=headers).json()["members"]
    assert last["user_id"] == user_id
    assert len(session.exec(select(MerchantUser)).all()) == 1


def test_only_the_owner_hands_a_store_over_and_only_to_the_team(client, buyer, owner, staff):  # noqa: F811
    headers, user_id = staff
    assert client.post(f"{TEAM}/{user_id}/make-owner", headers=headers).status_code == 403
    assert client.post(f"{TEAM}/{user_id}/make-owner", headers=buyer).status_code == 403
    stranger = client.get("/v1/auth/me", headers=buyer).json()["user_id"]
    assert client.post(f"{TEAM}/{stranger}/make-owner", headers=owner).status_code == 404
    assert client.get(TEAM, headers=owner).json()["can_change"] is True
