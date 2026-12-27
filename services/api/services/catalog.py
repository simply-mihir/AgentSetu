"""
Catalog queries shared by the REST and MCP layers.
Deterministic: the LLM only supplies constraints, it never picks products.
"""
from sqlmodel import Session, select

from ai.intent_parser import content_words, normalize_word, tokenize
from models.merchant import Merchant, Product


def product_dict(p: Product, merchant: Merchant) -> dict:
    return {
        "product_id": p.product_id,
        "merchant_id": p.merchant_id,
        "merchant_name": merchant.name,
        "name": p.name,
        "category": p.category,
        "price_inr": p.price_inr,
        "inventory_count": p.inventory_count,
        "availability": p.availability,
        "delivery_sla_days_min": p.delivery_sla_days_min,
        "delivery_sla_days_max": p.delivery_sla_days_max,
        "return_policy": p.return_policy,
        "merchant_rating": p.merchant_rating,
        "description": p.description,
        "image_url": p.image_url,
        "max_autonomous_spend_inr": merchant.max_autonomous_spend_inr,
        "approval_threshold_inr": merchant.approval_threshold_inr,
    }


def search_products(
    session: Session,
    *,
    category: str | None = None,
    max_price: int | None = None,
    delivery_sla: int | None = None,
    keyword: str | None = None,
    merchant_id: str | None = None,
) -> list[dict]:
    """Purchasable products of active merchants that match every filter."""
    query = (
        select(Product, Merchant)
        .where(Product.merchant_id == Merchant.merchant_id)
        .where(Merchant.is_active.is_(True), Product.availability.is_(True), Product.inventory_count > 0)
        .order_by(Product.id)
    )
    if max_price is not None:
        query = query.where(Product.price_inr <= max_price)
    if delivery_sla is not None:
        query = query.where(Product.delivery_sla_days_max <= delivery_sla)
    if merchant_id:
        query = query.where(Product.merchant_id == merchant_id)

    results = []
    for product, merchant in session.exec(query).all():
        own_category = product.category.lower()
        if own_category in {r.lower() for r in merchant.get_restricted_categories()}:
            continue
        if category and own_category != category.lower():
            continue
        if keyword and keyword.lower() not in f"{product.name}\n{product.description}\n{own_category}".lower():
            continue
        results.append(product_dict(product, merchant))
    return results


def _relevance(candidate: dict, terms: list[str]) -> float:
    """Share of the requested words found. A description-only match counts half."""
    title = tokenize(f"{candidate['name']} {candidate['category']}")
    description = tokenize(candidate["description"] or "")
    hits = sum(1.0 if t in title else 0.5 if t in description else 0.0 for t in terms)
    return round(hits / len(terms), 4)


def match_intent(session: Session, constraints: dict) -> list[dict]:
    """
    Products that satisfy a parsed intent, each with a `_relevance` from 0 to 1.
    `_loose` marks a product that has none of the keywords in its name or category:
    "compatible with laptops" in a description does not make a USB hub a laptop.

    The budget covers the whole order. A category is only a filter when there are
    no keywords, because it is the LLM's guess and may not be the merchant's label.
    """
    quantity = constraints.get("quantity") or 1
    budget = constraints.get("max_budget_inr")
    candidates = [
        c for c in search_products(session, delivery_sla=constraints.get("delivery_sla_days"))
        if c["inventory_count"] >= quantity and (not budget or c["price_inr"] * quantity <= budget)
    ]

    keywords = [normalize_word(w) for k in constraints.get("keywords") or [] for w in content_words(str(k))]
    keywords = list(dict.fromkeys(keywords))
    category = normalize_word(str(constraints.get("category") or ""))
    if keywords:
        for c in candidates:
            c["_match"] = _relevance(c, keywords)
        best = max((c["_match"] for c in candidates), default=0)
        candidates = [c for c in candidates if c["_match"] > 0 and c["_match"] >= best / 2]
    elif category:
        candidates = [c for c in candidates if category in tokenize(c["category"])]

    preferences = [normalize_word(str(p)) for p in constraints.get("quality_preferences") or []]
    terms = list(dict.fromkeys(keywords + preferences))
    for c in candidates:
        c.pop("_match", None)
        c["_loose"] = bool(keywords) and tokenize(f"{c['name']} {c['category']}").isdisjoint(keywords)
        c["_relevance"] = _relevance(c, terms) if terms else 1.0
    return candidates
