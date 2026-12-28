"""A buyer's basket: products put aside, grouped by store. Each store is a separate order."""
from sqlmodel import Session, and_, delete, func, select

from database import one_at_a_time, run_update
from errors import APIError, ErrorCode
from models.merchant import Merchant, Product
from models.order_line import BasketItem
from models.product_option import ProductOption
from models.user import User
from services import charges, purchase
from services.lines import MAX_LINES, MAX_QUANTITY
from services.options import label


def _rows(session: Session, user: User, merchant_id: str | None = None):
    query = (
        select(BasketItem, Merchant, Product, ProductOption)
        .join(Merchant, Merchant.merchant_id == BasketItem.merchant_id)
        .outerjoin(Product, and_(Product.merchant_id == BasketItem.merchant_id, Product.product_id == BasketItem.product_id))
        .outerjoin(ProductOption, and_(
            ProductOption.merchant_id == BasketItem.merchant_id, ProductOption.product_id == BasketItem.product_id))
        .where(BasketItem.user_id == user.user_id).order_by(BasketItem.id)
    )
    return session.exec(query.where(BasketItem.merchant_id == merchant_id) if merchant_id else query).all()


def unavailable(quantity: int, merchant: Merchant, product: Product | None) -> str | None:
    if not product or not product.availability or product.inventory_count <= 0:
        return "No longer on sale" if not product or not product.availability else "Out of stock"
    if not merchant.is_active:
        return "The store is closed at the moment"
    return f"Only {product.inventory_count} left" if product.inventory_count < quantity else None


def basket(session: Session, user: User) -> dict:
    stores: dict[str, dict] = {}
    for item, merchant, product, option in _rows(session, user):
        store = stores.setdefault(merchant.merchant_id, {
            "merchant_id": merchant.merchant_id, "merchant_name": merchant.name, "items": [], "items_inr": 0,
        })
        price = product.price_inr if product else 0
        store["items"].append({
            "product_id": item.product_id, "name": label(product.name, option) if product else item.product_id,
            "quantity": item.quantity, "price_inr": price, "image_url": product.image_url if product else "",
            "inventory_count": product.inventory_count if product else 0, "problem": unavailable(item.quantity, merchant, product),
        })
        store["items_inr"] += price * item.quantity
    for store in stores.values():
        cost, _ = charges.quote(session, store["merchant_id"], store["items_inr"])
        store["delivery_inr"], store["total_inr"] = cost.delivery_inr, charges.total(cost)
    return {"stores": list(stores.values()), "count": sum(len(s["items"]) for s in stores.values())}


def _mine(user: User, merchant_id: str, product_id: str):
    return and_(BasketItem.user_id == user.user_id, BasketItem.merchant_id == merchant_id, BasketItem.product_id == product_id)


def put(session: Session, user: User, merchant_id: str, product_id: str, quantity: int, add: bool) -> dict:
    """Set the quantity, or with `add` raise it by that much."""
    purchase.find_product(session, merchant_id, product_id)
    item = session.exec(select(BasketItem).where(_mine(user, merchant_id, product_id))).first()
    if not item:
        size = session.exec(select(func.count(BasketItem.id)).where(
            BasketItem.user_id == user.user_id, BasketItem.merchant_id == merchant_id)).one()
        if size >= MAX_LINES:
            raise APIError(ErrorCode.VALIDATION, f"One order can hold {MAX_LINES} different products.", 400)
        item = BasketItem(user_id=user.user_id, merchant_id=merchant_id, product_id=product_id, quantity=0)
    item.quantity = min(item.quantity + quantity, MAX_QUANTITY) if add else quantity
    session.add(item)
    with one_at_a_time(session):
        session.commit()
    return basket(session, user)


def remove(session: Session, user: User, merchant_id: str, product_id: str) -> dict:
    run_update(session, delete(BasketItem).where(_mine(user, merchant_id, product_id)))
    session.commit()
    return basket(session, user)


def check_out(session: Session, user: User, merchant_id: str, discount_code: str | None = None) -> dict:
    """Turn one store's part of the basket into an order. The basket stays as it is if that is refused."""
    rows = _rows(session, user, merchant_id)
    if not rows:
        raise APIError(ErrorCode.VALIDATION, "Your basket has nothing from this store.", 400)
    for item, merchant, product, option in rows:
        if problem := unavailable(item.quantity, merchant, product):
            name = label(product.name, option) if product else item.product_id
            raise APIError(ErrorCode.INVENTORY_CHANGED, f"{name}: {problem.lower()}. Change your basket first.", 409)
    # Removing the items first makes a double click order once.
    removed = run_update(session, delete(BasketItem).where(BasketItem.id.in_([item.id for item, *_ in rows])))
    if removed != len(rows):
        session.rollback()
        raise APIError(ErrorCode.CONFLICT, "Your basket just changed. Please look at it again.", 409)
    return purchase.start_order(session, user, merchant_id, [(item.product_id, item.quantity) for item, *_ in rows],
                                discount_code=discount_code)
