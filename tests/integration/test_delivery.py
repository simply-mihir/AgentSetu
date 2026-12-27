"""Addresses, shipping and who may see what."""
import json

import pytest
from sqlmodel import select

from models.audit import AuditEvent
from tests.integration.test_features import buyer, owner, set_refund_authority, simulate  # noqa: F401
from tests.integration.test_regressions import mcp, pay_link, shop, signup, start  # noqa: F401

HOME = {"recipient_name": "Asha Rao", "phone": "+91 98765 43210", "line1": "12 Lake Road", "line2": "",
        "city": "Bengaluru", "state": "Karnataka", "postal_code": "560 001"}
STORED = {**HOME, "phone": "9876543210", "postal_code": "560001"}


@pytest.fixture(autouse=True)
def earlier_address():
    """Replaces the conftest fixture: here, nobody has ordered before."""


def put(client, headers, txn, **changes):
    return client.put(f"/v1/delivery/{txn}/address", json={**HOME, **changes}, headers=headers)


def post(client, headers, txn, action, **body):
    return client.post(f"/v1/delivery/{txn}/{action}", json=body, headers=headers)


def get(client, headers, txn):
    return client.get(f"/v1/delivery/{txn}", headers=headers).json()["delivery"]


@pytest.fixture
def order(client, buyer, shop):  # noqa: F811
    return start(client, buyer)


@pytest.fixture
def paid(client, buyer, order):  # noqa: F811
    put(client, buyer, order)
    pay_link(client, buyer, order)
    assert simulate(client, buyer, order).json()["state"] == "RECEIPT_ISSUED"
    return order


class TestAddress:
    def test_needed_before_paying(self, client, buyer, order):  # noqa: F811
        r = pay_link(client, buyer, order)
        assert (r.status_code, r.json()["error"]["code"]) == (400, "ADDRESS_REQUIRED")
        assert put(client, buyer, order).json()["address"] == STORED
        assert pay_link(client, buyer, order).json()["payment_link_url"]

    def test_approval_survives_asking_for_the_address(self, client, buyer, shop):  # noqa: F811
        txn = start(client, buyer, "ghee")
        client.post("/v1/transactions/approve", json={"transaction_id": txn}, headers=buyer)
        assert pay_link(client, buyer, txn).json()["error"]["code"] == "ADDRESS_REQUIRED"
        put(client, buyer, txn)
        assert pay_link(client, buyer, txn).json()["payment_link_url"]

    def test_reused_for_the_next_order(self, client, buyer, paid):  # noqa: F811
        assert client.get("/v1/delivery/address", headers=buyer).json()["address"] == STORED
        txn = start(client, buyer, "turmeric")
        assert pay_link(client, buyer, txn).json()["payment_link_url"]
        assert get(client, buyer, txn)["address"] == STORED

    def test_never_another_buyers(self, client, paid):
        other = signup(client, "other@shop.com")[0]
        assert client.get("/v1/delivery/address", headers=other).json()["address"] is None
        assert client.get(f"/v1/delivery/{paid}", headers=other).status_code == 403
        assert put(client, other, paid).status_code == 403

    @pytest.mark.parametrize("change", [
        {"phone": "12345"}, {"phone": "1234567890"}, {"postal_code": "0123"}, {"city": " "}, {"line1": "x" * 121},
    ])
    def test_invalid_addresses_are_refused(self, client, buyer, order, change):  # noqa: F811
        assert put(client, buyer, order, **change).status_code == 422

    def test_can_change_until_sent(self, client, buyer, owner, paid):  # noqa: F811
        assert put(client, buyer, paid, city="Mysuru").json()["address"]["city"] == "Mysuru"
        post(client, owner, paid, "ship")
        assert put(client, buyer, paid).status_code == 409

    def test_not_for_closed_orders(self, client, buyer, order):  # noqa: F811
        client.post(f"/v1/payments/cancel/{order}", headers=buyer)
        assert put(client, buyer, order).status_code == 400

    def test_stays_out_of_the_audit_trail(self, session, paid):
        trail = " ".join(f"{e.input_summary} {e.result}" for e in session.exec(select(AuditEvent)).all())
        assert not any(value in trail for value in ("Asha", "9876543210", "Lake Road", "560001"))


class TestMerchant:
    def test_sees_the_address_only_after_payment(self, client, buyer, owner, order):  # noqa: F811
        put(client, buyer, order)
        assert get(client, owner, order)["address"] is None
        pay_link(client, buyer, order)
        assert client.get(f"/v1/transactions/{order}", headers=owner).json()["delivery"]["address"] is None
        simulate(client, buyer, order)
        assert client.get(f"/v1/transactions/{order}", headers=owner).json()["delivery"]["address"] == STORED

    def test_cannot_change_it(self, client, owner, paid):  # noqa: F811
        assert put(client, owner, paid).status_code == 403

    def test_ships_and_delivers(self, client, buyer, owner, paid):  # noqa: F811
        assert post(client, owner, paid, "delivered").status_code == 409  # not sent yet
        sent = post(client, owner, paid, "ship", carrier="India Post", tracking_number="AB1",
                    tracking_url="https://track.example/AB1").json()
        assert (sent["status"], sent["carrier"]) == ("SHIPPED", "India Post")
        corrected = post(client, owner, paid, "ship", tracking_number="AB2").json()
        assert (corrected["tracking_number"], corrected["shipped_at"]) == ("AB2", sent["shipped_at"])
        row = client.get("/v1/transactions/", headers=buyer).json()[0]
        assert row["delivery_status"] == "SHIPPED"
        assert post(client, owner, paid, "delivered").json()["status"] == "DELIVERED"
        assert post(client, owner, paid, "ship").status_code == 409

    def test_buyer_can_confirm_arrival_but_not_ship(self, client, buyer, owner, paid):  # noqa: F811
        assert post(client, buyer, paid, "ship").status_code == 403
        post(client, owner, paid, "ship")
        assert post(client, buyer, paid, "delivered").json()["status"] == "DELIVERED"
        receipt = client.get(f"/v1/payments/receipt/{paid}", headers=buyer).json()
        assert receipt["delivery"]["status"] == "DELIVERED"

    def test_other_stores_have_no_access(self, client, paid):
        stranger = signup(client, "stranger@shop.com", "MERCHANT_OWNER")[0]
        assert post(client, stranger, paid, "ship").status_code == 403

    def test_cannot_ship_unpaid_or_refunded_orders(self, client, session, buyer, owner, order):  # noqa: F811
        put(client, buyer, order)
        assert post(client, owner, order, "ship").status_code == 400
        pay_link(client, buyer, order)
        simulate(client, buyer, order)
        set_refund_authority(session, "agent_allowed")
        client.post("/v1/refunds/", json={"transaction_id": order, "reason": "x"}, headers=buyer)
        assert post(client, owner, order, "ship").status_code == 409

    @pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "track.example", "http:// x"])
    def test_tracking_link_must_be_a_web_address(self, client, owner, paid, url):  # noqa: F811
        assert post(client, owner, paid, "ship", tracking_url=url).status_code == 422


def test_agents_can_give_the_address(client, buyer, order):  # noqa: F811
    def call(name, **arguments):
        r = client.post("/v1/mcp", headers=buyer, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments},
        }).json()["result"]
        return r["isError"], json.loads(r["content"][0]["text"])

    failed, body = call("create_payment_link", transaction_id=order)
    assert failed and body["code"] == "ADDRESS_REQUIRED"
    failed, body = call("set_delivery_address", transaction_id=order, **{**HOME, "phone": "12"})
    assert failed and body["code"] == "VALIDATION_ERROR" and "10-digit" in json.dumps(body)
    failed, body = call("set_delivery_address", transaction_id=order, **HOME)
    assert not failed and body["delivery"]["address"] == STORED
    assert call("create_payment_link", transaction_id=order)[1]["payment_link_url"]
    assert call("get_transaction", transaction_id=order)[1]["delivery"]["status"] == "PENDING"
