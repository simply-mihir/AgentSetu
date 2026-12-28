"""Money the platform owes its stores."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlmodel import Session

from auth.dependencies import (
    assert_merchant_owner_or_admin,
    get_current_user,
    get_merchant_access,
    require_role,
)
from database import get_session
from errors import APIError, ErrorCode
from models.merchant_user import MerchantUserRole
from models.payout import PayoutStatus
from models.user import User, UserRole
from services import payouts

store_router = APIRouter()
router = APIRouter()
platform_admin = require_role(UserRole.PLATFORM_ADMIN)


class BankAccount(BaseModel):
    holder_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    ifsc: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{4}0[A-Za-z0-9]{6}$")]
    account_number: Annotated[str, AfterValidator(lambda n: "".join(n.split())), StringConstraints(pattern=r"^\s*\d(\s*\d){8,17}\s*$")]


class NewPayout(BaseModel):
    merchant_id: str


class Transfer(BaseModel):
    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=60)]


@store_router.get("/{merchant_id}/payouts", summary="What the store is owed, and earlier payouts")
def store_payouts(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    return payouts.store_overview(session, merchant_id)


@store_router.put("/{merchant_id}/payouts/account", summary="Set the bank account for payouts (owner only)")
def save_account(
    merchant_id: str, body: BankAccount, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    """Nobody else can send the store's money elsewhere, not even a manager or the platform."""
    if get_merchant_access(merchant_id, user, session).role != MerchantUserRole.OWNER:
        raise APIError(ErrorCode.FORBIDDEN, "Only the store's owner can change its bank account.", 403)
    payouts.save_account(session, user, merchant_id, body.holder_name, body.ifsc, body.account_number)
    return payouts.store_overview(session, merchant_id)


@router.get("/", summary="Stores that are owed money (platform)")
def owed(session: Session = Depends(get_session), user: User = Depends(platform_admin)):
    return {"stores": payouts.platform_overview(session)}


@router.post("/", status_code=201, summary="Start paying a store everything it can get now (platform)")
def start_payout(body: NewPayout, session: Session = Depends(get_session), user: User = Depends(platform_admin)):
    """No money moves. Make the transfer at the bank, then report it here."""
    return payouts.start(session, user, body.merchant_id)


@router.post("/{payout_id}/paid", summary="The transfer was made (platform)")
def payout_paid(payout_id: str, body: Transfer, session: Session = Depends(get_session), user: User = Depends(platform_admin)):
    return payouts.settle(session, payout_id, PayoutStatus.PAID, body.reference)


@router.post("/{payout_id}/cancel", summary="No transfer was made (platform)")
def cancel_payout(payout_id: str, session: Session = Depends(get_session), user: User = Depends(platform_admin)):
    return payouts.settle(session, payout_id, PayoutStatus.CANCELLED)
