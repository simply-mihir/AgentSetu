"""Reviews, and the rating they give a product in search and ranking."""
from sqlmodel import Session, func, select, update

from database import one_at_a_time, run_update
from errors import APIError, ErrorCode
from models.delivery import Delivery, DeliveryStatus
from models.merchant import Product
from models.product_option import ProductOption
from models.review import ProductRating, Review
from models.transaction import Transaction, TransactionState
from models.user import User, UserRole, UserStatus
from services.access import load_transaction, merchant_ids_for
from services.lines import lines_for, lines_of
from services.options import find_option
from utils.time import iso_utc, utc_now

# Ranking starts every product at 4 stars, as if five people had said so. One
# review moves it a little, many reviews replace it.
PRIOR_STARS, PRIOR_WEIGHT = 4.0, 5


def rating_fields(rating: ProductRating | None) -> dict:
    return {"review_count": rating.review_count if rating else 0,
            "review_average": round(rating.average, 1) if rating and rating.review_count else None}


def ratings_of(session: Session, merchant_id: str) -> dict[str, ProductRating]:
    """By product ID."""
    return {r.product_id: r for r in session.exec(select(ProductRating).where(ProductRating.merchant_id == merchant_id)).all()}


def _family(session: Session, merchant_id: str, product_id: str) -> list[str]:
    """This product and its other sizes and colours."""
    option = find_option(session, merchant_id, product_id)
    if not option:
        return [product_id]
    return sorted(session.exec(select(ProductOption.product_id).where(
        ProductOption.merchant_id == merchant_id, ProductOption.group_id == option.group_id)).all())


def _in_family(session: Session, merchant_id: str, product_id: str):
    return (Review.merchant_id == merchant_id, Review.product_id.in_(_family(session, merchant_id, product_id)))


def _summary(session: Session, merchant_id: str, product_id: str) -> tuple[int, float]:
    count, average = session.exec(select(func.count(Review.id), func.avg(Review.rating)).where(
        *_in_family(session, merchant_id, product_id))).one()
    return count, float(average or 0)


def _refresh_rating(session: Session, merchant_id: str, product_id: str) -> None:
    """After a review changed. The caller commits."""
    family = _family(session, merchant_id, product_id)
    for each in family:  # reviews saved at the same moment take turns, so each counts the other
        run_update(session, update(Product).where(Product.merchant_id == merchant_id, Product.product_id == each)
                   .values(merchant_rating=Product.merchant_rating).execution_options(synchronize_session=False))
    count, average = _summary(session, merchant_id, product_id)
    stars = round((PRIOR_STARS * PRIOR_WEIGHT + average * count) / (PRIOR_WEIGHT + count), 2)
    known = ratings_of(session, merchant_id)
    for each in family:
        run_update(session, update(Product).where(Product.merchant_id == merchant_id, Product.product_id == each)
                   .values(merchant_rating=stars))
        rating = known.get(each) or ProductRating(merchant_id=merchant_id, product_id=each, review_count=0, average=0)
        rating.review_count, rating.average = count, average
        session.add(rating)


def _review_dict(review: Review, author: User) -> dict:
    return {
        "review_id": review.review_id, "product_id": review.product_id, "rating": review.rating, "comment": review.comment,
        "reply": review.reply, "created_at": iso_utc(review.created_at), "edited": review.updated_at > review.created_at,
        "author": author.display_name.split()[0] if author.status == UserStatus.ACTIVE and author.display_name.strip() else "A customer",
    }


def _page(session: Session, conditions: tuple, limit: int, offset: int) -> list[dict]:
    rows = session.exec(select(Review, User).join(User, User.user_id == Review.user_id).where(*conditions)
                        .order_by(Review.created_at.desc(), Review.id.desc()).offset(offset).limit(limit)).all()
    return [_review_dict(review, author) for review, author in rows]


def for_product(session: Session, merchant_id: str, product_id: str, limit: int, offset: int) -> dict:
    count, average = _summary(session, merchant_id, product_id)
    return {"review_count": count, "review_average": round(average, 1) if count else None,
            "reviews": _page(session, _in_family(session, merchant_id, product_id), limit, offset)}


def for_store(session: Session, merchant_id: str, limit: int, offset: int) -> dict:
    mine = Review.merchant_id == merchant_id
    names = dict(session.exec(select(Product.product_id, Product.name).where(Product.merchant_id == merchant_id)).all())
    return {
        "review_count": session.exec(select(func.count(Review.id)).where(mine)).one(),
        "reviews": [{**r, "product_name": names.get(r["product_id"], r["product_id"])} for r in _page(session, (mine,), limit, offset)],
    }


def for_order(session: Session, user: User, transaction_id: str) -> dict:
    txn = load_transaction(session, user, transaction_id)
    delivery = session.exec(select(Delivery).where(Delivery.transaction_id == transaction_id)).first()
    if txn.buyer_id != user.user_id or txn.state != TransactionState.RECEIPT_ISSUED \
            or not delivery or delivery.status != DeliveryStatus.DELIVERED or txn.merchant_id in merchant_ids_for(session, user):
        return {"items": []}
    lines = lines_of(session, txn)
    ids = [line.product_id for line in lines]
    on_sale = set(session.exec(select(Product.product_id).where(Product.merchant_id == txn.merchant_id, Product.product_id.in_(ids))).all())
    mine = {r.product_id: r for r in session.exec(select(Review).where(
        Review.user_id == user.user_id, Review.merchant_id == txn.merchant_id, Review.product_id.in_(ids))).all()}
    return {"items": [{
        "merchant_id": txn.merchant_id, "product_id": line.product_id, "name": line.name,
        "review": _review_dict(mine[line.product_id], user) if line.product_id in mine else None,
    } for line in lines if line.product_id in on_sale]}


def _received(session: Session, user: User, merchant_id: str, product_id: str) -> bool:
    orders = list(session.exec(select(Transaction).join(Delivery, Delivery.transaction_id == Transaction.transaction_id).where(
        Transaction.buyer_id == user.user_id, Transaction.merchant_id == merchant_id,
        Transaction.state == TransactionState.RECEIPT_ISSUED, Delivery.status == DeliveryStatus.DELIVERED)).all())
    return any(line.product_id == product_id for lines in lines_for(session, orders).values() for line in lines)


def write(session: Session, user: User, merchant_id: str, product_id: str, stars: int, comment: str) -> dict:
    product = session.exec(select(Product).where(Product.merchant_id == merchant_id, Product.product_id == product_id)).first()
    if not product:
        raise APIError(ErrorCode.PRODUCT_NOT_FOUND, "This product is no longer in the catalog.", 404)
    if merchant_id in merchant_ids_for(session, user):
        raise APIError(ErrorCode.FORBIDDEN, "You work for this store, so you cannot review its products.", 403)
    if not _received(session, user, merchant_id, product_id):
        raise APIError(ErrorCode.FORBIDDEN, "You can review a product once your order has arrived.", 403)
    review = session.exec(select(Review).where(
        Review.user_id == user.user_id, Review.merchant_id == merchant_id, Review.product_id == product_id)).first()
    if review:
        review.rating, review.comment, review.updated_at = stars, comment, utc_now()
    else:
        now = utc_now()
        review = Review(user_id=user.user_id, merchant_id=merchant_id, product_id=product_id, rating=stars, comment=comment,
                        created_at=now, updated_at=now)
    session.add(review)
    with one_at_a_time(session):
        session.flush()
        _refresh_rating(session, merchant_id, product_id)
        session.commit()
    return _review_dict(review, user)


def _find(session: Session, review_id: str) -> Review:
    review = session.exec(select(Review).where(Review.review_id == review_id)).first()
    if not review:
        raise APIError(ErrorCode.NOT_FOUND, "Review not found.", 404)
    return review


def reply(session: Session, user: User, review_id: str, text: str) -> dict:
    review = _find(session, review_id)
    if review.merchant_id not in merchant_ids_for(session, user):
        raise APIError(ErrorCode.FORBIDDEN, "Only the store can answer this review.", 403)
    review.reply = text
    session.add(review)
    session.commit()
    author = session.exec(select(User).where(User.user_id == review.user_id)).one()
    return _review_dict(review, author)


def delete_review(session: Session, user: User, review_id: str) -> None:
    review = _find(session, review_id)
    if review.user_id != user.user_id and user.role != UserRole.PLATFORM_ADMIN:
        raise APIError(ErrorCode.FORBIDDEN, "You can only delete your own review.", 403)
    session.delete(review)
    session.flush()
    _refresh_rating(session, review.merchant_id, review.product_id)
    session.commit()
