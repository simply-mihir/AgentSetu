"""What the public manifest promises must match what the policy engine does."""
from datetime import timedelta

import pytest
from sqlmodel import select

from models.merchant import Merchant, Product
from policy.engine import PolicyDecision, PolicyEngine
from services.visibility_score import compute_visibility_score
from utils.time import utc_now

STORE = "limits-store"
PRODUCT = {"product_id": "p1", "name": "Lamp", "category": "home", "price_inr": 100}


@pytest.fixture
def owner(client):
    signup = client.post("/v1/auth/signup", json={
        "email": "limits@example.com", "password": "TestPass123!", "role": "MERCHANT_OWNER"})
    headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
    assert client.post("/v1/merchants/import", headers=headers, json={
        "merchant_id": STORE, "merchant_name": "Limits", "max_autonomous_spend_inr": 500,
        "approval_threshold_inr": 1500, "products": [PRODUCT]}).status_code == 200
    return headers


def test_manifest_limits_match_the_policy_engine(client, session, owner):
    limits = client.get(f"/v1/merchants/{STORE}/arm").json()["policies"]
    assert (limits["approval_required_above_inr"], limits["max_order_inr"]) == (500, 1500)

    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == STORE)).one()

    def decide(price):
        product = Product(merchant_id=STORE, product_id="x", name="X", category="home", price_inr=price, inventory_count=5)
        return PolicyEngine().evaluate(merchant, product, price).decision

    assert decide(limits["approval_required_above_inr"]) == PolicyDecision.ALLOW
    assert decide(limits["approval_required_above_inr"] + 1) == PolicyDecision.NEEDS_APPROVAL
    assert decide(limits["max_order_inr"]) == PolicyDecision.NEEDS_APPROVAL
    assert decide(limits["max_order_inr"] + 1) == PolicyDecision.DENY


@pytest.mark.parametrize("change", ["edit", "remove"])
def test_changing_a_product_makes_the_store_fresh_again(client, session, owner, change):
    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == STORE)).one()
    merchant.updated_at = utc_now() - timedelta(days=30)
    session.add(merchant)
    session.commit()
    before = compute_visibility_score(STORE, session).arm_freshness

    url = f"/v1/merchants/{STORE}/products/p1"
    answer = client.put(url, headers=owner, json={**PRODUCT, "price_inr": 120}) if change == "edit" else client.delete(url, headers=owner)
    assert answer.status_code == 200
    session.expire_all()
    assert compute_visibility_score(STORE, session).arm_freshness > before
