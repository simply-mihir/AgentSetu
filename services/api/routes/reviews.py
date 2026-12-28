"""Product reviews: buyers write them, everyone reads them, stores can answer."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlmodel import Session

from auth.dependencies import get_current_user, get_merchant_access
from database import get_session
from models.user import User
from services import reviews
from utils.numbers import MAX_NUMBER

router = APIRouter()
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Offset = Annotated[int, Query(ge=0, le=MAX_NUMBER)]
Limit = Annotated[int, Query(ge=1, le=100)]


class ReviewInput(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: LongText = ""


class Reply(BaseModel):
    reply: LongText = Field(description="Empty removes it")


@router.get("/products/{merchant_id}/{product_id}", summary="Reviews of a product (public)")
def product_reviews(
    merchant_id: str, product_id: str, limit: Limit = 20, offset: Offset = 0, session: Session = Depends(get_session),
):
    """Sizes and colours of the same thing share their reviews."""
    return reviews.for_product(session, merchant_id, product_id, limit, offset)


@router.put("/products/{merchant_id}/{product_id}", summary="Review a product you received, or change your review")
def write_review(
    merchant_id: str, product_id: str, body: ReviewInput,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return reviews.write(session, user, merchant_id, product_id, body.rating, body.comment)


@router.get("/orders/{transaction_id}", summary="What you can review in an order, with your reviews")
def order_reviews(transaction_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return reviews.for_order(session, user, transaction_id)


@router.get("/stores/{merchant_id}", summary="All reviews of a store's products")
def store_reviews(
    merchant_id: str, limit: Limit = 50, offset: Offset = 0,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    get_merchant_access(merchant_id, user, session)
    return reviews.for_store(session, merchant_id, limit, offset)


@router.put("/{review_id}/reply", summary="Answer a review of your store's product")
def reply(review_id: str, body: Reply, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return reviews.reply(session, user, review_id, body.reply)


@router.delete("/{review_id}", summary="Delete your review, or an abusive one as the platform")
def delete_review(review_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    reviews.delete_review(session, user, review_id)
    return {"success": True}
