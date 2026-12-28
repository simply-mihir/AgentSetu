"""Which products a parsed request finds, using the demo catalog."""
import json
from pathlib import Path

import pytest

from ai.intent_parser import normalize_word
from ai.orchestrator import _sanitize_llm_output, buyer_orchestrator
from config import settings
from models.merchant import Merchant, Product
from services.catalog import match_intent, product_dict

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


class TestOtherNames:
    @pytest.mark.parametrize("keywords,expected", [
        (("mobile stand",), "Adjustable Phone Stand"),
        (("mobile",), "Adjustable Phone Stand"),
        (("haldi",), "Organic Turmeric Powder 250g"),
        (("jeera powder",), "Roasted Cumin Powder 100g"),
        (("badam",), "California Almonds 250g"),
        (("headphones",), "Wireless Earbuds Pro"),
        (("lal mirch",), "Kashmiri Red Chilli 200g"),
        (("kali mirch",), "Black Pepper Powder 100g"),  # not chilli, though "mirch" alone is
    ])
    def test_built_in_names_work_without_an_llm(self, catalog, keywords, expected):
        ranked, _ = search(catalog, *keywords)
        assert (ranked[0]["name"], ranked[0]["_loose"]) == (expected, False)

    def test_the_buyers_own_word_ranks_first(self, catalog):
        catalog.add(Product(merchant_id="m1", product_id="mob", name="Mobile Stand", category="electronics",
                            price_inr=9999, inventory_count=5, availability=True))
        catalog.add(Merchant(merchant_id="m1", name="M"))
        catalog.commit()
        ranked, _ = search(catalog, "mobile stand")
        assert [c["name"] for c in ranked[:2]] == ["Mobile Stand", "Adjustable Phone Stand"]

    def test_names_from_the_llm_are_used(self, catalog):
        assert search(catalog, "dongle")[0] == []
        ranked, _ = search(catalog, "dongle", related_terms={"dongle": ["USB hub", "docking station"]})
        assert [(c["name"], c["_loose"]) for c in ranked] == [("7-in-1 USB Hub", False)]

    def test_part_of_a_name_is_not_enough(self, catalog):
        ranked, _ = search(catalog, "locker", related_terms={"locker": ["bank vault"]})
        assert ranked == []  # not the power bank

    @pytest.mark.parametrize("related", ["phone", ["phone"], {"dongle": "hub"}, {"dongle": [None, 5]}, {"": [""]}])
    def test_malformed_llm_output_is_harmless(self, catalog, related):
        constraints = _sanitize_llm_output({"keywords": ["dongle"], "related_terms": related})
        assert match_intent(catalog, constraints) == []


class TestSql:
    @pytest.mark.parametrize("name,keyword", [("Mixed Berries", "berry"), ("Dry Berry Mix", "berries"), ("Glass Jar", "glass")])
    def test_the_sql_filter_keeps_every_word_form(self, catalog, name, keyword):
        catalog.add(Merchant(merchant_id="m1", name="M"))
        catalog.add(Product(merchant_id="m1", product_id="x", name=name, category="other", price_inr=10,
                            inventory_count=5, availability=True))
        catalog.commit()
        assert [c["name"] for c in search(catalog, keyword)[0]] == [name]

    def test_only_possible_matches_are_loaded(self, catalog, monkeypatch):
        loaded = []
        monkeypatch.setattr("services.catalog.product_dict", lambda p, m, o, *_: loaded.append(p.name) or product_dict(p, m))
        search(catalog, "honey")
        assert loaded == ["Organic Raw Honey 500g"]

    def test_budget_and_stock_cover_the_whole_order(self, catalog):
        price = search(catalog, "honey")[0][0]["price_inr"]
        assert search(catalog, "honey", quantity=2, max_budget_inr=price * 2)[0]
        assert not search(catalog, "honey", quantity=2, max_budget_inr=price * 2 - 1)[0]
        assert not search(catalog, "honey", quantity=11)[0]


def test_browsing_finds_other_names_too(client, catalog):
    def names(keyword):
        return [p["name"] for p in client.get("/v1/discover/", params={"keyword": keyword}).json()["results"]]
    assert names("haldi") == ["Organic Turmeric Powder 250g"]
    assert names("phone") == names("mobile") == ["Adjustable Phone Stand"]
    assert names("100%") == names("_") == []


def test_a_loose_match_is_explained_plainly_without_the_llm(catalog, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "sk-would-be-used")
    monkeypatch.setattr(buyer_orchestrator, "_client", object())  # any LLM call would raise and be logged
    ranked, constraints = search(catalog, "gaming laptop")
    text = buyer_orchestrator.generate_comparison(ranked, constraints, ranked[0])
    assert text.startswith("I found no product named “gaming laptop”. The closest is 7-in-1 USB Hub")
    assert "best" not in text.lower()
