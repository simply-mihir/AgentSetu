"""The buyer's basket. Checking out a store's part of it starts a normal order."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from models.user import User
from services import basket
from services.lines import MAX_QUANTITY

router = APIRouter()


class BasketChange(BaseModel):
    quantity: int = Field(default=1, ge=1, le=MAX_QUANTITY)
    add: bool = Field(default=False, description="Add to the quantity that is there, instead of replacing it")


class CheckOut(BaseModel):
    discount_code: str | None = Field(default=None, max_length=40)


@router.get("", summary="Your basket, grouped by store")
def get_basket(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return basket.basket(session, user)


@router.put("/{merchant_id}/{product_id}", summary="Put a product in the basket, or change its quantity")
def put_item(
    merchant_id: str, product_id: str, body: BasketChange,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return basket.put(session, user, merchant_id, product_id, body.quantity, body.add)


@router.delete("/{merchant_id}/{product_id}", summary="Take a product out of the basket")
def remove_item(
    merchant_id: str, product_id: str,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return basket.remove(session, user, merchant_id, product_id)


@router.post("/{merchant_id}/checkout", summary="Order everything in the basket from one store")
def check_out(
    merchant_id: str, body: CheckOut | None = None,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return basket.check_out(session, user, merchant_id, body.discount_code if body else None)
