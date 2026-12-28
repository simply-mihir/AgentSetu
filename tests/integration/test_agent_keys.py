"""Agent keys: what an agent may do with one, its own limits, and taking it away."""
import json
from datetime import timedelta

import pytest
from sqlmodel import select

from models.agent_key import AgentKey, AgentOrder
from models.transaction import Transaction, TransactionState
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop, signup  # noqa: F401
from utils.time import utc_now

PASSWORD = "TestPass123!"
KEYS = "/v1/agents/keys"


def make_key(client, headers, **changes):
    body = {"name": "Kitchen bot", "max_order_inr": 1000, "daily_limit_inr": 2000, "password": PASSWORD, **changes}
    r = client.post(KEYS, json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def bearer(key):
    return {"Authorization": f"Bearer {key['key']}"}


def tool(client, headers, name, **arguments):
    r = client.post("/v1/mcp/tools/call", json={"name": name, "arguments": arguments}, headers=headers)
    return r.status_code, json.loads(r.json()["content"][0]["text"]) if r.status_code == 200 else r.json()["error"]


def choose(client, headers, quantity=1):
    """An order for the shop's product, started by an agent."""
    _, order = tool(client, headers, "process_purchase_intent", message="buy turmeric")
    status, choice = tool(client, headers, "select_product", transaction_id=order["transaction_id"],
                          merchant_id="shop", product_id="turmeric", quantity=quantity)
    assert status == 200, choice
    return order["transaction_id"], choice


@pytest.fixture
def key(client, buyer, shop):  # noqa: F811
    return make_key(client, buyer)


def test_the_key_is_shown_once_and_stored_as_a_hash(client, buyer, key, session):  # noqa: F811
    listed = client.get(KEYS, headers=buyer).json()["keys"]
    assert [k["name"] for k in listed] == ["Kitchen bot"] and "key" not in listed[0]
    assert listed[0]["last_four"] == key["key"][-4:]
    stored = session.exec(select(AgentKey)).one()
    assert key["key"] not in json.dumps(stored.model_dump(), default=str)


@pytest.mark.parametrize("changes,status", [
    ({"password": "wrong"}, 400), ({"name": "  "}, 422), ({"max_order_inr": 0}, 422),
    ({"max_order_inr": 3000}, 422), ({"daily_limit_inr": 10**12}, 422),
])
def test_bad_requests_make_no_key(client, buyer, changes, status):  # noqa: F811
    body = {"name": "Bot", "max_order_inr": 1000, "daily_limit_inr": 2000, "password": PASSWORD, **changes}
    assert client.post(KEYS, json=body, headers=buyer).status_code == status
    assert client.get(KEYS, headers=buyer).json()["keys"] == []


@pytest.mark.parametrize("method,path", [
    ("GET", "/v1/auth/me"), ("GET", KEYS), ("GET", "/v1/transactions/"), ("GET", "/v1/buyers/me/policy"),
    ("GET", "/v1/merchants/mine"), ("GET", "/v1/audit/"),
])
def test_a_key_opens_nothing_but_the_agent_tools(client, key, method, path):
    assert client.request(method, path, headers=bearer(key)).status_code == 401


def test_an_agent_buys_within_its_limits(client, buyer, key):  # noqa: F811
    txn, choice = choose(client, bearer(key))
    assert choice["policy"]["decision"] == "ALLOW"
    status, link = tool(client, bearer(key), "create_payment_link", transaction_id=txn)
    assert status == 200 and link["payment_link_url"]
    assert client.get("/v1/transactions/", headers=buyer).json()[0]["agent_name"] == "Kitchen bot"
    assert client.get(f"/v1/transactions/{txn}", headers=buyer).json()["agent_name"] == "Kitchen bot"
    assert client.get(KEYS, headers=buyer).json()["keys"][0]["last_used_at"]


def test_the_limit_per_order_is_the_lower_one(client, buyer, shop):  # noqa: F811
    small = bearer(make_key(client, buyer, max_order_inr=50))
    txn, choice = choose(client, small)
    assert choice["policy"]["decision"] == "DENY" and "OVER_LIMIT" in choice["policy"]["reason_codes"]
    assert tool(client, small, "create_payment_link", transaction_id=txn)[0] == 403
    # A generous key does not lift the buyer's own limits.
    policy = {"per_transaction_auto_limit_inr": 10, "approval_threshold_inr": 20, "daily_limit_inr": 5000}
    assert client.put("/v1/buyers/me/policy", json=policy, headers=buyer).status_code == 200
    big = bearer(make_key(client, buyer, max_order_inr=100_000, daily_limit_inr=100_000))
    assert choose(client, big)[1]["policy"]["decision"] == "DENY"


def test_the_daily_limit_counts_only_what_this_key_ordered(client, buyer, shop):  # noqa: F811
    first = make_key(client, buyer, name="One", max_order_inr=200, daily_limit_inr=200)
    second = make_key(client, buyer, name="Two", max_order_inr=200, daily_limit_inr=200)
    txn, _ = choose(client, bearer(first))
    assert tool(client, bearer(first), "create_payment_link", transaction_id=txn)[0] == 200
    again, choice = choose(client, bearer(first))
    assert choice["policy"]["reason_codes"] == ["DAILY_LIMIT_EXCEEDED"]
    assert "this agent key's daily limit" in choice["policy"]["message"]
    assert tool(client, bearer(first), "create_payment_link", transaction_id=again)[0] == 403
    assert choose(client, bearer(second))[1]["policy"]["decision"] == "ALLOW"


def test_only_a_trusted_key_can_approve(client, buyer, key):  # noqa: F811
    limits = {"per_transaction_auto_limit_inr": 0, "approval_threshold_inr": 5000, "daily_limit_inr": 5000}
    client.put("/v1/buyers/me/policy", json=limits, headers=buyer)
    txn, choice = choose(client, bearer(key))
    assert choice["policy"]["decision"] == "NEEDS_APPROVAL"
    status, error = tool(client, bearer(key), "approve_transaction", transaction_id=txn)
    assert (status, error["code"]) == (403, "BUYER_APPROVAL_REQUIRED")
    # The buyer says yes in the app, and the agent goes on.
    assert client.post("/v1/transactions/approve", json={"transaction_id": txn}, headers=buyer).status_code == 200
    assert tool(client, bearer(key), "create_payment_link", transaction_id=txn)[1]["payment_link_url"]

    trusted = bearer(make_key(client, buyer, name="Trusted", can_approve=True))
    txn, _ = choose(client, trusted)
    assert tool(client, trusted, "approve_transaction", transaction_id=txn)[0] == 200


def test_a_key_reaches_only_orders_it_started(client, buyer, key):  # noqa: F811
    mine = paid_order(client, buyer)
    other = bearer(make_key(client, buyer, name="Other"))
    theirs, _ = choose(client, other)
    correlation = client.get(f"/v1/transactions/{mine}", headers=buyer).json()["correlation_id"]
    for txn in (mine, theirs, "txn_nothing"):
        for name, more in [("get_transaction", {}), ("get_receipt", {}), ("verify_payment", {}), ("cancel_order", {}),
                           ("create_payment_link", {}), ("approve_transaction", {}), ("request_refund", {"reason": "x"}),
                           ("select_product", {"merchant_id": "shop", "product_id": "turmeric"})]:
            assert tool(client, bearer(key), name, transaction_id=txn, **more)[0] == 404, name
    assert tool(client, bearer(key), "get_audit_timeline", correlation_id=correlation)[0] == 404
    assert tool(client, bearer(key), "get_audit_timeline", correlation_id=mine)[0] == 404
    assert tool(client, bearer(key), "list_transactions")[1]["total"] == 0
    assert tool(client, other, "list_transactions")[1]["total"] == 1


def test_a_store_owners_key_does_not_see_the_stores_sales(client, buyer, owner):  # noqa: F811
    sale = paid_order(client, buyer)
    headers = bearer(make_key(client, owner))
    assert tool(client, headers, "list_transactions")[1]["total"] == 0
    assert tool(client, headers, "get_transaction", transaction_id=sale)[0] == 404


def test_a_revoked_key_stops_at_once(client, buyer, key):  # noqa: F811
    stranger = signup(client, "stranger@x.com")[0]
    assert client.delete(f"{KEYS}/{key['key_id']}", headers=stranger).status_code == 404
    assert tool(client, bearer(key), "list_transactions")[0] == 200
    assert client.delete(f"{KEYS}/{key['key_id']}", headers=buyer).status_code == 200
    assert tool(client, bearer(key), "list_transactions")[0] == 401
    assert client.delete(f"{KEYS}/{key['key_id']}", headers=buyer).status_code == 404


def test_a_new_password_revokes_every_key(client, buyer, key):  # noqa: F811
    body = {"current_password": PASSWORD, "new_password": "Another456!"}
    assert client.post("/v1/auth/change-password", json=body, headers=buyer).status_code == 200
    assert tool(client, bearer(key), "list_transactions")[0] == 401


def test_deleting_the_account_removes_keys_but_not_the_order(client, buyer, key, session):  # noqa: F811
    txn, _ = choose(client, bearer(key))
    assert client.post("/v1/auth/delete-account", json={"password": PASSWORD}, headers=buyer).status_code == 200
    assert session.exec(select(AgentKey)).all() == session.exec(select(AgentOrder)).all() == []
    assert session.exec(select(Transaction).where(Transaction.transaction_id == txn)).one()
    assert tool(client, bearer(key), "list_transactions")[0] == 401


def test_yesterdays_orders_do_not_count(client, buyer, session, shop):  # noqa: F811
    headers = bearer(make_key(client, buyer, max_order_inr=200, daily_limit_inr=200))
    txn, _ = choose(client, headers)
    row = session.exec(select(Transaction).where(Transaction.transaction_id == txn)).one()
    row.state, row.created_at = TransactionState.RECEIPT_ISSUED, utc_now() - timedelta(days=2)
    session.add(row)
    session.commit()
    assert choose(client, headers)[1]["policy"]["decision"] == "ALLOW"
