"""When a store gets an email about low stock."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session

from auth.dependencies import (
    assert_merchant_owner_or_admin,
    get_current_user,
    get_merchant_access,
)
from database import get_session
from models.user import User
from services import stock_alerts

router = APIRouter()


class StockAlertInput(BaseModel):
    low_stock_at: int | None = Field(ge=0, le=10_000_000)


@router.get("/{merchant_id}/stock-alert", summary="When you get an email about low stock")
def get_alert(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    get_merchant_access(merchant_id, user, session)
    return {"low_stock_at": stock_alerts.low_stock_at(session, merchant_id)}


@router.put("/{merchant_id}/stock-alert", summary="Get an email when this many or fewer are left. 0: only when sold out, null: never")
def set_alert(
    merchant_id: str, body: StockAlertInput,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    stock_alerts.set_low_stock_at(session, merchant_id, body.low_stock_at)
    return {"low_stock_at": body.low_stock_at}
