"""Delivery routes. Buyers give an address, stores say when an order is sent."""
from fastapi import APIRouter, Depends
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from models.user import User
from services import delivery
from services.access import load_transaction

router = APIRouter()


@router.get("/address", summary="The address of your latest order")
def get_saved_address(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return {"address": delivery.saved_address(session, user.user_id)}


@router.get("/{transaction_id}", summary="Delivery status of an order")
def get_delivery(
    transaction_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return {"delivery": delivery.delivery_for(session, user, load_transaction(session, user, transaction_id))}


@router.put("/{transaction_id}/address", summary="Set the delivery address (buyer, until the order is sent)")
def set_address(
    transaction_id: str, body: delivery.Address,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return delivery.set_address(session, user, transaction_id, body)


@router.post("/{transaction_id}/ship", summary="Mark an order as sent, or correct its tracking (store)")
def ship(
    transaction_id: str, body: delivery.Shipment,
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return delivery.ship(session, user, transaction_id, body)


@router.post("/{transaction_id}/delivered", summary="Confirm that an order arrived (store or buyer)")
def confirm_delivered(
    transaction_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    return delivery.confirm_delivered(session, user, transaction_id)
