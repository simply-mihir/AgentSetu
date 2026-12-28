"""Products a buyer saved for later. Nothing is reserved, and the price is the one of today."""
from sqlmodel import Session, and_, delete, func, select

from database import one_at_a_time, run_update
from errors import APIError, ErrorCode
from models.merchant import Merchant, Product
from models.product_option import ProductOption
from models.review import ProductRating, WishlistItem
from models.user import User
from services import purchase
from services.basket import unavailable
from services.options import label
from services.reviews import rating_fields

MAX_ITEMS = 200


def _mine(user: User, merchant_id: str, product_id: str):
    return and_(WishlistItem.user_id == user.user_id, WishlistItem.merchant_id == merchant_id, WishlistItem.product_id == product_id)


def wishlist(session: Session, user: User) -> dict:
    same = (WishlistItem.merchant_id, WishlistItem.product_id)
    rows = session.exec(
        select(WishlistItem, Merchant, Product, ProductOption, ProductRating)  # type: ignore[call-overload]  # typed for up to four
        .join(Merchant, Merchant.merchant_id == WishlistItem.merchant_id)
        .outerjoin(Product, and_(Product.merchant_id == same[0], Product.product_id == same[1]))
        .outerjoin(ProductOption, and_(ProductOption.merchant_id == same[0], ProductOption.product_id == same[1]))
        .outerjoin(ProductRating, and_(ProductRating.merchant_id == same[0], ProductRating.product_id == same[1]))
        .where(WishlistItem.user_id == user.user_id).order_by(WishlistItem.id.desc())
    ).all()
    return {"items": [{
        "merchant_id": item.merchant_id, "merchant_name": merchant.name, "product_id": item.product_id,
        "name": label(product.name, option) if product else item.product_id,
        "price_inr": product.price_inr if product else item.price_inr, "saved_price_inr": item.price_inr,
        "image_url": product.image_url if product else "", "problem": unavailable(1, merchant, product), **rating_fields(rating),
    } for item, merchant, product, option, rating in rows]}


def save(session: Session, user: User, merchant_id: str, product_id: str) -> dict:
    _, product = purchase.find_product(session, merchant_id, product_id)
    if not session.exec(select(WishlistItem.id).where(_mine(user, merchant_id, product_id))).first():
        if session.exec(select(func.count(WishlistItem.id)).where(WishlistItem.user_id == user.user_id)).one() >= MAX_ITEMS:
            raise APIError(ErrorCode.VALIDATION, f"You can save {MAX_ITEMS} products. Remove one first.", 400)
        session.add(WishlistItem(user_id=user.user_id, merchant_id=merchant_id, product_id=product_id, price_inr=product.price_inr))
        with one_at_a_time(session):
            session.commit()
    return wishlist(session, user)


def remove(session: Session, user: User, merchant_id: str, product_id: str) -> dict:
    run_update(session, delete(WishlistItem).where(_mine(user, merchant_id, product_id)))
    session.commit()
    return wishlist(session, user)
