"""Products a buyer saved for later."""
from fastapi import APIRouter, Depends
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from models.user import User
from services import wishlist

router = APIRouter()


@router.get("", summary="Your saved products, newest first")
def get_wishlist(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return wishlist.wishlist(session, user)


@router.put("/{merchant_id}/{product_id}", summary="Save a product")
def save(merchant_id: str, product_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return wishlist.save(session, user, merchant_id, product_id)


@router.delete("/{merchant_id}/{product_id}", summary="Remove a saved product")
def remove(merchant_id: str, product_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return wishlist.remove(session, user, merchant_id, product_id)
