"""Emails about products that run low or sell out."""
import pytest
from sqlmodel import select

from models.user import User
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop  # noqa: F401


@pytest.fixture(autouse=True)
def confirmed(shop, owner, outbox, session):  # noqa: F811
    for user in session.exec(select(User)).all():
        user.email_verified = True
        session.add(user)
    session.commit()


def alerts(outbox):  # noqa: F811
    return [m["Subject"] for m in outbox if m["Subject"].startswith(("Running low", "Sold out"))]


def alert_at(client, headers, count):
    return client.put("/v1/merchants/shop/stock-alert", headers=headers, json={"low_stock_at": count})


def test_one_email_when_it_runs_low_and_one_when_it_is_sold_out(client, buyer, owner, outbox):  # noqa: F811
    assert client.get("/v1/merchants/shop/stock-alert", headers=owner).json() == {"low_stock_at": 5}
    assert alert_at(client, owner, 3).json() == {"low_stock_at": 3}
    paid_order(client, buyer, "turmeric")
    assert alerts(outbox) == []  # 4 left
    paid_order(client, buyer, "turmeric")
    assert len(alerts(outbox)) == 1 and alerts(outbox)[0].startswith("Running low: ")
    assert "3 left" in text(next(m for m in outbox if m["Subject"] == alerts(outbox)[0]))
    paid_order(client, buyer, "turmeric")
    assert len(alerts(outbox)) == 1  # 2 left, already reported
    paid_order(client, buyer, "turmeric", quantity=2)
    assert len(alerts(outbox)) == 2 and alerts(outbox)[1].startswith("Sold out: ")


@pytest.mark.parametrize("count, expected", [(0, 1), (None, 0)])
def test_only_when_sold_out_or_never(client, buyer, owner, outbox, count, expected):  # noqa: F811
    assert alert_at(client, owner, count).json() == {"low_stock_at": count}
    assert client.get("/v1/merchants/shop/stock-alert", headers=owner).json() == {"low_stock_at": count}
    paid_order(client, buyer, "turmeric", quantity=2)
    paid_order(client, buyer, "turmeric", quantity=2)
    assert alerts(outbox) == []
    paid_order(client, buyer, "turmeric")
    assert len(alerts(outbox)) == expected


def test_who_may_see_and_change_it(client, buyer, owner):  # noqa: F811
    assert client.get("/v1/merchants/shop/stock-alert", headers=buyer).status_code == 403
    assert alert_at(client, buyer, 1).status_code == 403
    assert alert_at(client, owner, -1).status_code == 422
    assert client.put("/v1/merchants/shop/stock-alert", headers=owner, json={}).status_code == 422
