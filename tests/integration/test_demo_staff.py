"""The built-in demo stores send orders and answer refunds by themselves."""
from datetime import timedelta

import pytest
from sqlmodel import select

from audit import seals
from config import settings
from models.delivery import Delivery
from models.merchant_user import MerchantUser
from models.refund import Refund
from models.user import User
from services import demo_staff
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop  # noqa: F401
from utils.time import utc_now

pytestmark = pytest.mark.usefixtures("shop")


@pytest.fixture
def unowned(session, shop):  # noqa: F811
    for member in session.exec(select(MerchantUser)).all():
        session.delete(member)
    session.commit()


def run(session, minutes):
    return demo_staff.run_stores(session, ["shop", "not-there"], utc_now() + timedelta(minutes=minutes))


def status(session):
    session.expire_all()
    return session.exec(select(Delivery.status)).one()


def test_an_order_is_sent_and_arrives(client, session, buyer, unowned):  # noqa: F811
    txn = paid_order(client, buyer)
    assert run(session, 0) == 0 and status(session) == "PENDING"
    assert run(session, 1.1) == 1 and status(session) == "SHIPPED"
    assert run(session, 1.1) == 0
    assert run(session, 2.2) == 1 and status(session) == "DELIVERED"
    assert run(session, 9) == 0 and seals.check(session, txn)["status"] == "intact"


def test_a_refund_is_approved(client, session, buyer, unowned):  # noqa: F811
    txn = paid_order(client, buyer)
    client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "Broken"}, headers=buyer)
    run(session, 1.1)
    refund = session.exec(select(Refund)).one()
    session.refresh(refund)
    assert (refund.status, refund.decision_note) == ("PROCESSED", demo_staff.NOTE)


def test_a_store_with_an_owner_is_left_alone(client, session, buyer, owner):  # noqa: F811
    paid_order(client, buyer)
    assert run(session, 9) == 0 and status(session) == "PENDING"


def test_nobody_can_sign_in_as_staff(client, session, unowned):
    run(session, 0)
    assert session.exec(select(User).where(User.email == demo_staff.EMAIL)).one()
    for password in ("!", "", "TestPass123!"):
        assert client.post("/v1/auth/login", json={"email": demo_staff.EMAIL, "password": password}).status_code in (401, 422)


@pytest.mark.parametrize("name,value", [("app_mode", "production"), ("app_mode", "sandbox"), ("razorpay_key_id", "rzp_live_x")])
def test_only_in_demo_mode(monkeypatch, name, value):
    monkeypatch.setattr(settings, name, value)
    assert demo_staff.start_demo_staff(["shop"]) is None
