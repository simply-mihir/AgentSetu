"""The sample store of a demo visitor."""
import pytest
from sqlmodel import func, select

from audit import seals
from config import settings
from models.delivery import Delivery
from models.demo_store import DemoStore
from models.merchant import Merchant, Product
from models.transaction import Transaction
from services import demo, payouts
from tests.integration.test_features import buyer  # noqa: F401
from tests.integration.test_regressions import shop  # noqa: F401


def visit(client, role="store"):
    r = client.post("/v1/auth/demo", json={"role": role})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def owner(client):
    return visit(client)


@pytest.fixture
def store(client, owner):
    [store] = client.get("/v1/merchants/mine", headers=owner).json()["merchants"]
    return store["merchant_id"]


def test_it_has_a_month_of_history(client, session, owner, store):
    sales = client.get("/v1/transactions/?limit=100", headers=owner)
    assert len(sales.json()) == len(demo.ORDERS)
    days = client.get(f"/v1/analytics/{store}/timeseries?days=30", headers=owner)
    assert days.status_code == 200 and "280" in days.text
    statuses = {status: count for status, count in session.exec(select(Delivery.status, func.count()).group_by(Delivery.status)).all()}
    assert statuses["PENDING"] >= 2 and statuses["SHIPPED"] >= 1 and statuses["DELIVERED"] > 15
    [refund] = client.get("/v1/refunds/?status=REQUESTED", headers=owner).json()["refunds"]
    assert refund["amount_inr"] == 349
    for txn in session.exec(select(Transaction.transaction_id)).all():
        assert seals.check(session, txn)["status"] == "intact"


def test_the_visitor_can_run_it(client, session, owner, store):
    waiting = session.exec(select(Delivery.transaction_id).where(Delivery.status == "PENDING")).first()
    assert client.post(f"/v1/delivery/{waiting}/ship", json={}, headers=owner).status_code == 200
    [refund] = client.get("/v1/refunds/?status=REQUESTED", headers=owner).json()["refunds"]
    decided = client.post(f"/v1/refunds/{refund['refund_id']}/approve", json={}, headers=owner)
    assert decided.status_code == 200 and decided.json()["status"] == "PROCESSED", decided.text


@pytest.mark.parametrize("hold_days", [0, 7, 30])
def test_its_payouts_add_up(client, session, monkeypatch, hold_days):
    monkeypatch.setattr(settings, "payout_hold_days", hold_days)
    owner = visit(client)
    [store] = client.get("/v1/merchants/mine", headers=owner).json()["merchants"]
    before = client.get(f"/v1/merchants/{store['merchant_id']}/payouts", headers=owner).json()
    assert len(before["payouts"]) == 1 and before["waiting_inr"] > 0
    if hold_days == 7:
        assert before["available_inr"] > 0
        assert payouts.pay_everyone(session) == 1


def test_only_its_visitor_finds_it(client, session, shop, buyer, owner, store):  # noqa: F811
    def found(headers):
        r = client.post("/v1/transactions/intent", json={"message": "darjeeling"}, headers=headers)
        return [c["merchant_id"] for c in r.json()["candidates"]]
    assert found(owner) == [store] and found(buyer) == [] and found(visit(client)) != [store]
    assert store not in client.get("/v1/merchants/?limit=100").text
    assert store not in client.get("/v1/discover/?keyword=darjeeling").text
    for tool, arguments in (("list_merchants", {}), ("discover_products", {"keyword": "darjeeling"})):
        assert store not in client.post("/v1/mcp/tools/call", json={"name": tool, "arguments": arguments}).text


def test_buyers_get_no_store_and_bad_roles_are_refused(client, session):
    visit(client, "buyer")
    assert client.post("/v1/auth/demo").status_code == 200  # as older clients ask for it
    assert session.exec(select(DemoStore)).first() is None
    assert client.post("/v1/auth/demo", json={"role": "admin"}).status_code == 422


def test_no_demo_store_outside_demo_mode(client, monkeypatch):
    monkeypatch.setattr(settings, "app_mode", "production")
    assert client.post("/v1/auth/demo", json={"role": "store"}).status_code == 404


def test_starter_stores_never_sell_out(client, session):
    session.add(Merchant(merchant_id="organickart-01", name="OrganicKart"))
    session.flush()
    for name, left in [("ok-honey-500", 0), ("ok-turmeric-250", 7)]:
        session.add(Product(product_id=name, merchant_id="organickart-01", name=name, category="grocery", price_inr=100, inventory_count=left))
    session.commit()
    visit(client, "buyer")
    session.expire_all()
    left = dict(session.exec(select(Product.product_id, Product.inventory_count).where(Product.merchant_id == "organickart-01")).all())
    assert left == {"ok-honey-500": 18, "ok-turmeric-250": 7}  # there is still enough turmeric
