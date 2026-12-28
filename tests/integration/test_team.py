"""Inviting people to a store, their rights, and removing them."""
from datetime import timedelta

import pytest
from sqlmodel import select

from models.merchant import Merchant
from models.merchant_invite import MerchantInvite
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop, signup  # noqa: F401

TEAM = "/v1/merchants/shop/team"


def invite(client, owner, role="OPERATOR"):  # noqa: F811
    r = client.post(f"{TEAM}/invites", json={"role": role}, headers=owner)
    assert r.status_code == 200, r.text
    return r.json()["url"].split("#token=")[1]


def join(client, headers, token):
    return client.post("/v1/team/join", json={"token": token}, headers=headers)


@pytest.fixture
def staff(client, owner):  # noqa: F811
    """Someone who had a buyer account and now handles orders. Returns headers and user ID."""
    headers, user_id = signup(client, "staff@shop.com")
    assert join(client, headers, invite(client, owner)).status_code == 200
    return headers, user_id


def test_a_new_colleague_handles_orders_but_not_the_catalog(client, buyer, owner, staff):  # noqa: F811
    headers, _ = staff
    txn = paid_order(client, buyer)
    assert client.get("/v1/auth/me", headers=headers).json()["role"] == "MERCHANT_OPERATOR"
    assert [m["role"] for m in client.get("/v1/merchants/mine", headers=headers).json()["merchants"]] == ["OPERATOR"]
    assert len(client.get("/v1/transactions/?scope=sales", headers=headers).json()) == 1
    assert client.post(f"/v1/delivery/{txn}/ship", json={}, headers=headers).status_code == 200
    assert client.patch("/v1/merchants/shop", json={"name": "Mine"}, headers=headers).status_code == 403
    assert client.post(f"{TEAM}/invites", json={"role": "ADMIN"}, headers=headers).status_code == 403


def test_a_link_shows_the_store_and_works_once(client, owner):  # noqa: F811
    token = invite(client, owner, "ADMIN")
    preview = client.post("/v1/team/preview", json={"token": token}).json()
    assert preview == {"merchant_id": "shop", "merchant_name": "Shop", "role": "ADMIN"}
    first, second = signup(client, "a@shop.com")[0], signup(client, "b@shop.com")[0]
    assert join(client, first, token).json()["account_role"] == "MERCHANT_ADMIN"
    assert join(client, second, token).json()["error"]["code"] == "INVALID_LINK"
    assert client.get("/v1/merchants/mine", headers=second).json()["merchants"] == []
    assert client.patch("/v1/merchants/shop", json={"name": "New"}, headers=first).status_code == 200


def test_joining_twice_keeps_the_link_for_someone_else(client, owner, staff):  # noqa: F811
    token = invite(client, owner, "ADMIN")
    assert join(client, staff[0], token).status_code == 409
    assert join(client, owner, token).status_code == 409
    assert client.post("/v1/team/preview", json={"token": token}).status_code == 200


def test_expired_cancelled_and_made_up_links_fail(client, session, owner):  # noqa: F811
    headers = signup(client, "late@shop.com")[0]
    expired = invite(client, owner)
    row = session.exec(select(MerchantInvite)).one()
    row.expires_at -= timedelta(days=8)
    session.add(row)
    session.commit()
    cancelled = invite(client, owner)
    [listed] = client.get(TEAM, headers=owner).json()["invites"]
    assert client.delete(f"{TEAM}/invites/{listed['id']}", headers=owner).status_code == 200
    for token in (expired, cancelled, "made-up"):
        assert join(client, headers, token).status_code == 400
        assert client.post("/v1/team/preview", json={"token": token}).status_code == 400


def test_the_raw_token_is_not_stored(client, session, owner):  # noqa: F811
    token = invite(client, owner)
    assert token not in str(session.exec(select(MerchantInvite)).one().model_dump())


def test_owner_changes_a_role_and_removes_people(client, buyer, owner, staff):  # noqa: F811
    headers, user_id = staff
    txn = paid_order(client, buyer)
    assert client.patch(f"{TEAM}/{user_id}", json={"role": "ADMIN"}, headers=owner).status_code == 200
    assert client.patch("/v1/merchants/shop", json={"name": "New"}, headers=headers).status_code == 200
    # An admin manages the store, not its people.
    assert client.delete(f"{TEAM}/{client.get(TEAM, headers=owner).json()['members'][0]['user_id']}", headers=headers).status_code == 403
    assert client.delete(f"{TEAM}/{user_id}", headers=owner).status_code == 200
    assert client.get(TEAM, headers=headers).status_code == 403
    assert client.get(f"/v1/transactions/{txn}", headers=headers).status_code == 403
    assert client.delete(f"{TEAM}/{user_id}", headers=owner).status_code == 404


def test_staff_can_leave_but_the_owner_cannot(client, owner, staff):  # noqa: F811
    headers, user_id = staff
    members = client.get(TEAM, headers=headers).json()
    assert (members["can_change"], [m["email"] for m in members["members"]]) == (False, [None, "staff@shop.com"])
    owner_id = members["members"][0]["user_id"]
    assert client.delete(f"{TEAM}/{owner_id}", headers=owner).status_code == 403
    assert client.patch(f"{TEAM}/{owner_id}", json={"role": "OPERATOR"}, headers=owner).status_code == 403
    assert client.delete(f"{TEAM}/{user_id}", headers=headers).status_code == 200
    assert client.get(TEAM, headers=headers).status_code == 403


def test_other_stores_and_strangers_have_no_access(client, session, buyer, owner):  # noqa: F811
    session.add(Merchant(merchant_id="other", name="Other"))
    session.commit()
    token = invite(client, owner)
    invite_id = client.get(TEAM, headers=owner).json()["invites"][0]["id"]
    assert client.post("/v1/merchants/other/team/invites", json={"role": "ADMIN"}, headers=owner).status_code == 403
    assert client.delete(f"/v1/merchants/other/team/invites/{invite_id}", headers=owner).status_code == 403
    assert client.get(TEAM, headers=buyer).status_code == 403
    assert client.get(TEAM).status_code == 401
    assert client.post("/v1/team/join", json={"token": token}).status_code == 401
    assert client.post(f"{TEAM}/invites", json={"role": "OWNER"}, headers=owner).status_code == 422
