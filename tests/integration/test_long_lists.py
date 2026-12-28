"""Nothing disappears once a list is longer than one page, and agents can cancel and refund."""
import csv
import io
from datetime import timedelta

import pytest
from sqlmodel import select

from models.merchant import Product
from models.refund import Refund
from models.transaction import Transaction, TransactionState
from models.user import User
from tests.integration.test_features import buyer, owner, paid_order, set_refund_authority  # noqa: F401
from tests.integration.test_regressions import mcp, pay_link, shop, start, state_of  # noqa: F401
from utils.time import utc_now


@pytest.fixture
def busy_store(session, buyer, owner):  # noqa: F811
    """One old refund request, and 60 newer ones that were paid."""
    buyer_id = session.exec(select(User.user_id).where(User.email == "buyer@shop.com")).one()
    for i in range(61):
        txn = Transaction(buyer_id=buyer_id, buyer_intent=f"honey {i}", merchant_id="shop", merchant_name="Shop",
                          product_name="Honey", amount_inr=449, state=TransactionState.RECEIPT_ISSUED,
                          created_at=utc_now() - timedelta(hours=i))
        session.add(txn)
        session.flush()
        session.add(Refund(transaction_id=txn.transaction_id, merchant_id="shop", buyer_id=buyer_id, amount_inr=449,
                           status="REQUESTED" if i == 60 else "PROCESSED", created_at=txn.created_at))
    session.commit()


def test_an_old_refund_request_can_still_be_found(client, owner, busy_store):  # noqa: F811
    r = client.get("/v1/refunds/?merchant_id=shop&status=requested&status=FAILED", headers=owner)
    assert (len(r.json()["refunds"]), r.headers["X-Total-Count"]) == (1, "1")
    pages = [client.get(f"/v1/refunds/?offset={o}", headers=owner) for o in (0, 50)]
    assert [len(p.json()["refunds"]) for p in pages] == [50, 11]
    assert pages[0].headers["X-Total-Count"] == "61"
    assert len({r["refund_id"] for p in pages for r in p.json()["refunds"]}) == 61


def test_other_buyers_do_not_count(client, busy_store):
    from tests.integration.test_regressions import signup
    r = client.get("/v1/refunds/", headers=signup(client, "other@shop.com")[0])
    assert (r.json()["refunds"], r.headers["X-Total-Count"]) == ([], "0")


def test_agents_can_page_through_orders_and_products(client, session, buyer, busy_store):  # noqa: F811
    first, second = (mcp(client, buyer, "list_transactions", **page) for page in ({}, {"offset": 50}))
    assert [(len(p["transactions"]), p["total"]) for p in map(answer, (first, second))] == [(50, 61), (11, 61)]
    session.add_all(Product(product_id=f"p{i}", merchant_id="shop", name=f"Pen {i}", category="pens", price_inr=5,
                            inventory_count=1) for i in range(60))
    session.commit()
    found = answer(mcp(client, None, "discover_products", category="pens"))
    assert (len(found["products"]), found["total"]) == (50, 60)
    assert len(answer(mcp(client, None, "discover_products", category="pens", limit=5, offset=58))["products"]) == 2
    assert mcp(client, None, "discover_products", limit=0).status_code == 422


def answer(response):
    import json
    assert response.status_code == 200, response.text
    return json.loads(response.json()["content"][0]["text"])


def test_export_shows_refunds_and_delivery(client, session, buyer, owner):  # noqa: F811
    set_refund_authority(session, "agent_allowed")
    paid = paid_order(client, buyer)
    client.post("/v1/refunds/", json={"transaction_id": paid, "amount_inr": 49}, headers=buyer)
    unpaid = start(client, buyer)
    rows = {r["transaction_id"]: r for r in csv.DictReader(io.StringIO(
        client.get("/v1/transactions/export.csv", headers=buyer).text))}
    assert (rows[paid]["refund_status"], rows[paid]["refund_amount_inr"], rows[paid]["delivery_status"]) == ("PROCESSED", "49", "PENDING")
    assert (rows[unpaid]["refund_status"], rows[unpaid]["delivery_status"]) == ("", "")


def test_agent_cancels_before_and_refunds_after_payment(client, session, buyer, owner):  # noqa: F811
    unpaid = start(client, buyer)
    pay_link(client, buyer, unpaid)
    assert answer(mcp(client, buyer, "cancel_order", transaction_id=unpaid))["state"] == "CANCELLED"
    paid = paid_order(client, buyer)
    assert mcp(client, buyer, "cancel_order", transaction_id=paid).status_code == 400
    assert mcp(client, owner, "request_refund", transaction_id=paid, reason="x").status_code == 403
    assert mcp(client, buyer, "request_refund", transaction_id=paid, reason="x", amount_inr=450).status_code == 400
    refund = answer(mcp(client, buyer, "request_refund", transaction_id=paid, reason="broken", amount_inr=100))
    assert (refund["status"], refund["amount_inr"]) == ("REQUESTED", 100)
    assert state_of(session, paid) == "RECEIPT_ISSUED"
