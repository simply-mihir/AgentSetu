"""A store's delivery fee and discount codes."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, Field, model_validator
from sqlmodel import Session

from arm.generator import get_or_generate_arm
from arm.schema import Rupees
from auth.dependencies import (
    assert_merchant_owner_or_admin,
    get_current_user,
    get_merchant_access,
)
from database import get_session
from errors import APIError, ErrorCode
from models.charges import DiscountCode
from models.user import User
from services import charges
from services.purchase import one_at_a_time

router = APIRouter()

# Upper case, so buyers can type it either way.
Code = Annotated[str, Field(pattern=r"^\s*[A-Za-z0-9][A-Za-z0-9_-]{2,19}\s*$"), AfterValidator(lambda code: code.strip().upper())]


class DeliveryFee(BaseModel):
    delivery_fee_inr: Rupees
    free_delivery_from_inr: Annotated[int, Field(ge=1, le=10_000_000)] | None = None


class DiscountInput(BaseModel):
    percent: int | None = Field(default=None, ge=1, le=100)
    amount_inr: int | None = Field(default=None, ge=1, le=10_000_000)
    max_discount_inr: int | None = Field(default=None, ge=1, le=10_000_000)
    min_order_inr: Rupees = 0
    max_uses: int | None = Field(default=None, ge=1, le=10_000_000)
    once_per_buyer: bool = False
    last_day: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @model_validator(mode="after")
    def _one_kind(self):
        if (self.percent is None) == (self.amount_inr is None):
            raise ValueError("Give either percent or amount_inr")
        if self.max_discount_inr is not None and self.percent is None:
            raise ValueError("A maximum discount only goes with a percentage")
        return self


def _pricing(session: Session, merchant_id: str) -> dict:
    return {**charges.fee_fields(charges.store_charges(session, merchant_id)), "discounts": charges.discounts(session, merchant_id)}


@router.get("/{merchant_id}/pricing", summary="Delivery fee and discount codes")
def get_pricing(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    get_merchant_access(merchant_id, user, session)
    return _pricing(session, merchant_id)


@router.put("/{merchant_id}/pricing/delivery", summary="Set the delivery fee")
def set_delivery_fee(
    merchant_id: str, body: DeliveryFee,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    fee = charges.store_charges(session, merchant_id)
    fee.delivery_fee_inr = body.delivery_fee_inr
    fee.free_delivery_from_inr = body.free_delivery_from_inr
    session.add(fee)
    with one_at_a_time(session):
        session.commit()
    get_or_generate_arm(merchant_id, session, force_refresh=True)
    return _pricing(session, merchant_id)


@router.put("/{merchant_id}/pricing/discounts/{code}", summary="Add or change a discount code")
def save_discount(
    merchant_id: str, code: Code, body: DiscountInput,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    discount = charges.find_code(session, merchant_id, code, lock=True) or DiscountCode(merchant_id=merchant_id, code=code)
    try:
        last_day = date.fromisoformat(body.last_day) if body.last_day else None
    except ValueError:
        raise APIError(ErrorCode.VALIDATION, "That day does not exist.", 422) from None
    for name, value in {**body.model_dump(), "last_day": last_day}.items():
        setattr(discount, name, value)
    session.add(discount)
    with one_at_a_time(session):
        session.commit()
    return _pricing(session, merchant_id)


@router.delete("/{merchant_id}/pricing/discounts/{code}", summary="Remove a discount code")
def delete_discount(
    merchant_id: str, code: Code, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    if discount := charges.find_code(session, merchant_id, code):
        session.delete(discount)
        session.commit()
    return _pricing(session, merchant_id)
