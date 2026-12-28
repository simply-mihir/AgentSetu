"""The platform's fee, and payouts that need nobody while money is only test money."""
import pytest
from sqlmodel import select

from config import settings
from models.payout import OrderFee, Payout
from models.refund import Refund
from services import payouts
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_features import (  # noqa: F401
    buyer,
    owner,
    paid_order,
    set_refund_authority,
)
from tests.integration.test_payouts import ACCOUNT, STORE, sent
from tests.integration.test_regressions import shop  # noqa: F401

pytestmark = pytest.mark.usefixtures("shop")


def overview(client, owner):  # noqa: F811
    return client.get(STORE, headers=owner).json()


def give_account(client, owner):  # noqa: F811
    r = client.put(f"{STORE}/account", json=ACCOUNT, headers=owner)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_fee_comes_off_what_a_store_gets(client, session, buyer, owner):  # noqa: F811
    txn = paid_order(client, buyer)  # ₹449, and 2% of it is ₹8.98
    data = overview(client, owner)
    assert (data["waiting_inr"], data["fees_inr"], data["fee_percent"]) == (440, 9, 2)
    sent(session, txn)
    assert overview(client, owner)["available_inr"] == 440


def test_a_new_fee_does_not_change_earlier_orders(client, session, monkeypatch, buyer, owner):  # noqa: F811
    paid_order(client, buyer)
    monkeypatch.setattr(settings, "platform_fee_percent", 10)
    assert overview(client, owner)["fees_inr"] == 9
    paid_order(client, buyer)
    assert overview(client, owner)["fees_inr"] == 9 + 45
    monkeypatch.setattr(settings, "platform_fee_percent", 0)
    paid_order(client, buyer)
    assert overview(client, owner)["fees_inr"] == 9 + 45 and len(session.exec(select(OrderFee)).all()) == 2


def test_a_refund_gives_its_share_of_the_fee_back(client, session, buyer, owner):  # noqa: F811
    txn = paid_order(client, buyer)
    set_refund_authority(session, "agent_allowed")
    client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "", "amount_inr": 249}, headers=buyer)
    assert session.exec(select(Refund.status)).one() == "PROCESSED"
    data = overview(client, owner)
    assert (data["waiting_inr"], data["fees_inr"]) == (196, 4)


def test_a_store_is_paid_as_soon_as_it_gives_its_account(client, session, buyer, owner, outbox):  # noqa: F811
    from models.user import User
    for user in session.exec(select(User)).all():
        user.email_verified = True
    session.commit()
    sent(session, paid_order(client, buyer))
    assert payouts.pay_everyone(session) == 0  # nowhere to send it
    outbox.clear()
    data = give_account(client, owner)
    [payout] = data["payouts"]
    assert (payout["status"], payout["amount_inr"], data["available_inr"]) == ("PAID", 440, 0)
    assert payout["reference"].startswith("SIM") and data["automatic"]
    assert payout["reference"] in text(outbox[-1])


def test_later_money_follows_by_itself_and_only_once(client, session, buyer, owner):  # noqa: F811
    give_account(client, owner)
    txn = paid_order(client, buyer)
    assert payouts.pay_everyone(session) == 0  # not sent yet
    sent(session, txn)
    assert payouts.pay_everyone(session) == 1
    assert payouts.pay_everyone(session) == 0
    [payout] = session.exec(select(Payout)).all()
    assert payout.amount_inr == 440 and payout.created_by == "agentsetu" and payout.settled_at


@pytest.mark.parametrize("name,value", [
    ("razorpay_key_id", "rzp_live_x"), ("app_mode", "production"), ("app_mode", "sandbox"), ("automatic_payouts", False),
])
def test_never_automatic_with_real_money(client, session, monkeypatch, buyer, owner, name, value):  # noqa: F811
    sent(session, paid_order(client, buyer))
    monkeypatch.setattr(settings, name, value)
    assert not settings.payouts_automatic and payouts.start_automatic_payouts() is None
    assert give_account(client, owner)["payouts"] == []


def test_the_background_job_stops(monkeypatch):
    stop = payouts.start_automatic_payouts()
    assert stop is not None
    stop.set()
