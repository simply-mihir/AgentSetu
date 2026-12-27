"""Which products a parsed request finds, using the demo catalog."""
import json
from pathlib import Path

import pytest

from ai.intent_parser import normalize_word
from ai.orchestrator import buyer_orchestrator
from config import settings
from models.merchant import Merchant, Product
from services.catalog import match_intent

SEED = Path(__file__).parents[2] / "services" / "api" / "data" / "seed_merchants.json"


@pytest.fixture
def catalog(session):
    for m in json.loads(SEED.read_text()):
        session.add(Merchant(merchant_id=m["merchant_id"], name=m["merchant_name"], category=m["category"]))
        for p in m["products"]:
            session.add(Product(
                merchant_id=m["merchant_id"], product_id=p["product_id"], name=p["name"], category=p["category"],
                price_inr=p["price_inr"], description=p["description"], inventory_count=10, availability=True,
                merchant_rating=p["merchant_rating"],
                delivery_sla_days_min=p["delivery_sla_days"][0], delivery_sla_days_max=p["delivery_sla_days"][-1],
            ))
    session.commit()
    return session


def search(session, *keywords, **constraints):
    constraints = {"keywords": list(keywords), **constraints}
    return buyer_orchestrator.score_candidates(match_intent(session, constraints), constraints), constraints


class TestWordForms:
    @pytest.mark.parametrize("words", [
        ("charge", "charges", "charger", "chargers", "charging", "charged"),
        ("clean", "cleaner", "cleaning"),
        ("roasted", "roaster", "roasting"),
        ("spice", "spices"),
        ("berry", "berries"),
    ])
    def test_forms_of_a_word_match(self, words):
        assert len({normalize_word(w) for w in words}) == 1

    @pytest.mark.parametrize("a,b", [("corner", "corn"), ("poster", "post"), ("ring", "r"), ("powder", "power"), ("glass", "glas")])
    def test_different_words_stay_apart(self, a, b):
        assert normalize_word(a) != normalize_word(b)


class TestDemoCatalog:
    def test_a_charger_request_finds_the_charging_cable_first(self, catalog):
        ranked, _ = search(catalog, "phone charger", "fast charger", max_budget_inr=500)
        assert ranked[0]["name"] == "USB-C Fast Charging Cable 2m"
        assert ranked[0]["_loose"] is False

    @pytest.mark.parametrize("keywords,expected", [
        (("USB-C cable",), "USB-C Fast Charging Cable 2m"),
        (("honey",), "Organic Raw Honey 500g"),
        (("phone stand", "desk"), "Adjustable Phone Stand"),
        (("turmeric",), "Organic Turmeric Powder 250g"),
        (("wireless earbuds",), "Wireless Earbuds Pro"),
        (("power bank",), "10000mAh Power Bank"),
    ])
    def test_named_products_are_confident_matches(self, catalog, keywords, expected):
        ranked, _ = search(catalog, *keywords)
        assert (ranked[0]["name"], ranked[0]["_loose"]) == (expected, False)

    def test_a_category_name_is_a_confident_match(self, catalog):
        ranked, _ = search(catalog, "spices")
        assert ranked[0]["category"] == "spices"
        assert ranked[0]["_loose"] is False

    def test_a_word_found_only_in_a_description_is_not_a_confident_match(self, catalog):
        ranked, _ = search(catalog, "gaming laptop")
        assert [(c["name"], c["_loose"]) for c in ranked] == [("7-in-1 USB Hub", True)]

    def test_a_category_search_without_keywords_is_not_loose(self, catalog):
        ranked, _ = search(catalog, category="nuts")
        assert [(c["name"], c["_loose"]) for c in ranked] == [("California Almonds 250g", False)]


def test_a_loose_match_is_explained_plainly_without_the_llm(catalog, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "sk-would-be-used")
    monkeypatch.setattr(buyer_orchestrator, "_client", object())  # any LLM call would raise and be logged
    ranked, constraints = search(catalog, "gaming laptop")
    text = buyer_orchestrator.generate_comparison(ranked, constraints, ranked[0])
    assert text.startswith("I found no product named “gaming laptop”. The closest is 7-in-1 USB Hub")
    assert "best" not in text.lower()
