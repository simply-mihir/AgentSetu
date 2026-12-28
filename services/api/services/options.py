"""Sizes and colours: which products are choices of the same thing."""
import json

from sqlmodel import Session, delete, select

from database import run_update
from errors import APIError, ErrorCode
from models.merchant import Product
from models.product_option import ProductOption


def label(name: str, option: ProductOption | None) -> str:
    """'T-shirt (M, Red)', for orders and lists."""
    return f"{name} ({', '.join(option.options.values())})" if option else name


def option_fields(option: ProductOption | None) -> dict:
    return {"group_id": option.group_id if option else None, "options": option.options if option else {}}


def find_option(session: Session, merchant_id: str, product_id: str) -> ProductOption | None:
    return session.exec(select(ProductOption).where(
        ProductOption.merchant_id == merchant_id, ProductOption.product_id == product_id)).first()


def options_of(session: Session, merchant_id: str) -> dict[str, ProductOption]:
    """By product ID."""
    rows = session.exec(select(ProductOption).where(ProductOption.merchant_id == merchant_id)).all()
    return {row.product_id: row for row in rows}


def save_option(session: Session, merchant_id: str, product_id: str, group_id: str | None, options: dict[str, str]) -> None:
    """Without a group, the product stands alone. The caller commits."""
    current = find_option(session, merchant_id, product_id)
    if not group_id:
        if current:
            session.delete(current)
        return
    for other in session.exec(select(ProductOption).where(
        ProductOption.merchant_id == merchant_id, ProductOption.group_id == group_id, ProductOption.product_id != product_id,
    )).all():
        if other.options == options:
            raise APIError(ErrorCode.VALIDATION, f"Another product already is {', '.join(options.values())}.", 422)
    current = current or ProductOption(merchant_id=merchant_id, product_id=product_id, group_id=group_id, options_json="")
    current.group_id, current.options_json = group_id, json.dumps(options, ensure_ascii=False)
    session.add(current)


def forget_option(session: Session, merchant_id: str, product_id: str) -> None:
    run_update(session, delete(ProductOption).where(
        ProductOption.merchant_id == merchant_id, ProductOption.product_id == product_id))


def one_per_group(session: Session, ranked: list[dict], limit: int) -> tuple[list[dict], int]:
    """
    The best `limit` results, where choices of the same thing count once: the best
    one stands for the group and lists what else can be bought in `variants`.
    Also returns how many different things there are.
    """
    seen, results = set(), []
    for product in ranked:
        key = (product["merchant_id"], product["group_id"] or product["product_id"], bool(product["group_id"]))
        if key not in seen:
            seen.add(key)
            results.append(product)
    results = results[:limit]
    for product in results:
        if product["group_id"]:
            product["variants"] = _choices(session, product["merchant_id"], product["group_id"])
    return results, len(seen)


def _choices(session: Session, merchant_id: str, group_id: str) -> list[dict]:
    rows = session.exec(
        select(Product, ProductOption)
        .where(Product.merchant_id == ProductOption.merchant_id, Product.product_id == ProductOption.product_id)
        .where(ProductOption.merchant_id == merchant_id, ProductOption.group_id == group_id)
        .where(Product.availability.is_(True), Product.inventory_count > 0).order_by(Product.id).limit(100)
    ).all()
    return [{
        "product_id": p.product_id, "name": p.name, "options": o.options, "price_inr": p.price_inr,
        "inventory_count": p.inventory_count, "image_url": p.image_url,
    } for p, o in rows]
