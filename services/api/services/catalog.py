"""
Catalog queries shared by the REST and MCP layers.
Deterministic: the LLM only supplies constraints, it never picks products.
"""
from sqlmodel import Session, and_, col, func, or_, select

from ai.intent_parser import content_words, normalize_word, tokenize
from ai.synonyms import Term, alternatives
from models.charges import StoreCharges
from models.demo_store import DemoStore
from models.merchant import Merchant, Product
from models.product_option import ProductOption
from models.review import ProductRating
from services.charges import fee_fields
from services.options import option_fields
from services.reviews import rating_fields
from utils.numbers import clamp


def product_dict(p: Product, merchant: Merchant, option: ProductOption | None = None, charges: StoreCharges | None = None,
                 rating: ProductRating | None = None) -> dict:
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
        **option_fields(option),
        **fee_fields(charges),
        **rating_fields(rating),
    }


def _title(name: str, category: str, options: dict[str, str]) -> str:
    """What a product is, for matching words: a red shirt is called red by its colour option."""
    return " ".join([name, category, *options, *options.values()])


SYNONYM_WEIGHT = 0.8  # the buyer's own word counts slightly more than another name for it


def _starts_like(column, stem: str):
    """SQL filter for a stem: may match too much, never too little. Python does the exact check."""
    forms = [stem, stem[:-1] + "ies"] if stem.endswith("y") else [stem]  # 'berry' also stands for 'berries'
    return or_(*(column.icontains(form, autoescape=True) for form in forms))


def _mentions(terms: set[Term], include_description: bool = False):
    """SQL filter for products that may mention any of these names."""
    columns = [Product.name, Product.category, ProductOption.options_json] + ([Product.description] if include_description else [])
    # One word of a phrase is enough here, and the longest is the most telling.
    return or_(*(_starts_like(c, max(term, key=len)) for term in terms for c in columns))


def shown_to(viewer: str | None = None):
    """Leaves out the demo stores of other people."""
    others = select(DemoStore.merchant_id)
    if viewer:
        others = others.where(DemoStore.owner_id != viewer)
    return col(Merchant.merchant_id).not_in(others)


def search_products(
    session: Session,
    *,
    category: str | None = None,
    max_price: int | None = None,
    delivery_sla: int | None = None,
    keyword: str | None = None,
    merchant_id: str | None = None,
    min_stock: int = 1,
    where=None,
    viewer: str | None = None,
) -> list[dict]:
    """
    Purchasable products of active merchants that match every filter. A keyword
    also finds other names for the same thing. `where` is an extra SQL condition.
    Demo stores are found by their own `viewer` only.
    """
    query = (
        select(Product, Merchant, ProductOption, StoreCharges, ProductRating)  # type: ignore[call-overload]  # typed for up to four
        .outerjoin(ProductOption, and_(
            ProductOption.merchant_id == Product.merchant_id, ProductOption.product_id == Product.product_id))
        .outerjoin(StoreCharges, StoreCharges.merchant_id == Product.merchant_id)
        .outerjoin(ProductRating, and_(
            ProductRating.merchant_id == Product.merchant_id, ProductRating.product_id == Product.product_id))
        .where(Product.merchant_id == Merchant.merchant_id)
        .where(Merchant.is_active.is_(True), Product.availability.is_(True), Product.inventory_count >= max(min_stock, 1))
        .where(shown_to(viewer))
        .order_by(Product.id)
    )
    if max_price is not None:
        query = query.where(Product.price_inr <= clamp(max_price))
    if delivery_sla is not None:
        query = query.where(Product.delivery_sla_days_max <= clamp(delivery_sla))
    if merchant_id:
        query = query.where(Product.merchant_id == merchant_id)
    if category:
        query = query.where(func.lower(Product.category) == category.lower())
    if where is not None:
        query = query.where(where)

    synonyms: set[Term] = set()
    if keyword:
        synonyms = set().union(*alternatives(content_words(keyword)).values())
        literal = or_(*(c.icontains(keyword, autoescape=True) for c in (
            Product.name, Product.description, Product.category, ProductOption.options_json)))
        query = query.where(or_(literal, _mentions(synonyms)) if synonyms else literal)

    results = []
    for product, merchant, option, charges, rating in session.exec(query).all():
        own_category = product.category.lower()
        if own_category in {r.lower() for r in merchant.get_restricted_categories()}:
            continue
        title_text = _title(product.name, own_category, option.options if option else {})
        if keyword and keyword.lower() not in f"{title_text}\n{product.description}".lower():
            title = tokenize(title_text)
            if not any(term <= title for term in synonyms):
                continue
        results.append(product_dict(product, merchant, option, charges, rating))
    return results


def _hit(stem: str, names: set[Term], title: set[str], description: set[str]) -> float:
    """How well a product matches one requested word, from 0 to 1."""
    if stem in title:
        return 1.0
    if any(name <= title for name in names):
        return SYNONYM_WEIGHT
    return 0.5 if stem in description else 0.0


def _wanted(constraints: dict) -> dict[str, set[Term]]:
    """Each requested word with its other names, from the built-in list and the LLM."""
    words = [w for k in constraints.get("keywords") or [] for w in content_words(str(k))]
    known = alternatives(words)
    wanted = {stem: known[stem] for stem in dict.fromkeys(normalize_word(w) for w in words)}
    for keyword, names in (constraints.get("related_terms") or {}).items():
        terms = {frozenset(tokenize(str(name))) for name in names} - {frozenset()}
        # "mobile phone" is one thing: another name for the phrase stands for each word in it.
        for stem in tokenize(str(keyword)) & wanted.keys():
            wanted[stem] = wanted[stem] | terms
    return wanted


def match_intent(session: Session, constraints: dict, viewer: str | None = None) -> list[dict]:
    """
    Products that satisfy a parsed intent, each with a `_relevance` from 0 to 1.
    `_loose` marks a product that has none of the keywords, nor another name for
    one, in its name or category: "compatible with laptops" in a description does
    not make a USB hub a laptop.

    The budget covers the whole order. A category is only a filter when there are
    no keywords, because it is the LLM's guess and may not be the merchant's label.
    """
    quantity = constraints.get("quantity") or 1
    budget = constraints.get("max_budget_inr")
    wanted = _wanted(constraints)
    category = normalize_word(str(constraints.get("category") or ""))

    where = None
    if wanted:
        where = _mentions({frozenset([stem]) for stem in wanted}, include_description=True)
        names = set().union(*wanted.values())
        if names:
            where = or_(where, _mentions(names))
    elif category:
        where = _starts_like(Product.category, category)
    candidates = search_products(
        session, delivery_sla=constraints.get("delivery_sla_days"), min_stock=quantity, where=where, viewer=viewer,
        max_price=budget // quantity if budget else None,
    )

    def relevance(c: dict, terms: dict[str, set[Term]]) -> float:
        title, description = tokenize(_title(c["name"], c["category"], c["options"])), tokenize(c["description"] or "")
        return round(sum(_hit(stem, names, title, description) for stem, names in terms.items()) / len(terms), 4)

    if wanted:
        for c in candidates:
            c["_match"] = relevance(c, wanted)
        best = max((c["_match"] for c in candidates), default=0)
        candidates = [c for c in candidates if c["_match"] > 0 and c["_match"] >= best / 2]
    elif category:
        candidates = [c for c in candidates if category in tokenize(c["category"])]

    preferences: dict[str, set[Term]] = {normalize_word(str(p)): set() for p in constraints.get("quality_preferences") or []}
    terms = {**preferences, **wanted}
    for c in candidates:
        c.pop("_match", None)
        title = tokenize(_title(c["name"], c["category"], c["options"]))
        c["_loose"] = bool(wanted) and all(_hit(stem, names, title, set()) == 0 for stem, names in wanted.items())
        c["_relevance"] = relevance(c, terms) if terms else 1.0
    return candidates
