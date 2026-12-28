"""Delivery fees and discount codes: total = products + delivery − discount."""
from sqlmodel import Session, func, select

from errors import APIError, ErrorCode
from models.charges import DiscountCode, OrderCharges, StoreCharges
from models.transaction import COMMITTED_STATES, Transaction
from utils.time import to_ist, utc_now

# ── What a store charges ────────────────────────────────────────────────────

def store_charges(session: Session, merchant_id: str) -> StoreCharges:
    return session.exec(select(StoreCharges).where(StoreCharges.merchant_id == merchant_id)).first() \
        or StoreCharges(merchant_id=merchant_id)


def fee_fields(charges: StoreCharges | None) -> dict:
    """For search results and the manifest."""
    return {"delivery_fee_inr": charges.delivery_fee_inr if charges else 0,
            "free_delivery_from_inr": charges.free_delivery_from_inr if charges else None}


def find_code(session: Session, merchant_id: str, code: str, lock: bool = False) -> DiscountCode | None:
    query = select(DiscountCode).where(DiscountCode.merchant_id == merchant_id, DiscountCode.code == code)
    return session.exec(query.with_for_update() if lock else query).first()


def _uses(merchant_id: str):
    """Orders that were paid with a code, or still can be. A cancelled order gives its use back."""
    return select(OrderCharges.discount_code, func.count(OrderCharges.id)).join(
        Transaction, Transaction.transaction_id == OrderCharges.transaction_id,
    ).where(
        Transaction.merchant_id == merchant_id, OrderCharges.discount_code.is_not(None), Transaction.state.in_(COMMITTED_STATES),
    ).group_by(OrderCharges.discount_code)


def discounts(session: Session, merchant_id: str) -> list[dict]:
    uses = dict(session.exec(_uses(merchant_id)).all())
    return [
        {**code.model_dump(exclude={"id", "merchant_id", "created_at"}), "uses": uses.get(code.code, 0), "problem": _expired(code)}
        for code in session.exec(select(DiscountCode).where(DiscountCode.merchant_id == merchant_id).order_by(DiscountCode.id)).all()
    ]


# ── What an order costs ─────────────────────────────────────────────────────

def _expired(code: DiscountCode) -> str | None:
    return "has expired" if code.last_day and to_ist(utc_now()).date() > code.last_day else None


def _refusal(session: Session, code: DiscountCode, items_inr: int, buyer_id: str, transaction_id: str) -> str | None:
    if expired := _expired(code):
        return expired
    if items_inr < code.min_order_inr:
        return f"needs an order of at least ₹{code.min_order_inr}"
    used = _uses(code.merchant_id).where(OrderCharges.discount_code == code.code, Transaction.transaction_id != transaction_id)
    if code.max_uses is not None and (found := session.exec(used).first()) and found[1] >= code.max_uses:
        return "has been used up"
    if code.once_per_buyer and session.exec(used.where(Transaction.buyer_id == buyer_id)).first():
        return "works once per buyer, and you have used it"
    return None


def quote(
    session: Session, merchant_id: str, items_inr: int, buyer_id: str = "", code: str | None = None,
    transaction_id: str = "", lock: bool = False,
) -> tuple[OrderCharges, str | None]:
    """The charges, and why the code does not count if it does not. `lock` makes the last use of a code go to one order."""
    fee = store_charges(session, merchant_id)
    free = fee.free_delivery_from_inr is not None and items_inr >= fee.free_delivery_from_inr
    charges = OrderCharges(transaction_id=transaction_id, items_inr=items_inr, delivery_inr=0 if free else fee.delivery_fee_inr)
    if not code:
        return charges, None
    discount = find_code(session, merchant_id, code, lock)
    refusal = _refusal(session, discount, items_inr, buyer_id, transaction_id) if discount else "does not exist"
    if refusal or not discount:
        return charges, f"The code {code} {refusal}."
    off = discount.amount_inr or items_inr * (discount.percent or 0) // 100
    if discount.max_discount_inr is not None:
        off = min(off, discount.max_discount_inr)
    # Only the products get cheaper, and ₹1 is the least that can be paid.
    charges.discount_inr = min(off, items_inr, items_inr + charges.delivery_inr - 1)
    charges.discount_code = code
    return charges, None


def total(charges: OrderCharges) -> int:
    return charges.items_inr + charges.delivery_inr - charges.discount_inr


def charges_of(session: Session, txn: Transaction) -> OrderCharges:
    return session.exec(select(OrderCharges).where(OrderCharges.transaction_id == txn.transaction_id)).first() \
        or OrderCharges(transaction_id=txn.transaction_id, items_inr=txn.amount_inr or 0)


def charge_dict(charges: OrderCharges) -> dict:
    return charges.model_dump(include={"items_inr", "delivery_inr", "discount_inr", "discount_code"})


def save_charges(session: Session, new: OrderCharges) -> None:
    """The caller commits."""
    row = session.exec(select(OrderCharges).where(OrderCharges.transaction_id == new.transaction_id)).first() or new
    for name, value in charge_dict(new).items():
        setattr(row, name, value)
    session.add(row)


def clean_code(code: str | None) -> str | None:
    """As typed by a buyer or an agent."""
    return (code or "").strip().upper()[:40] or None


def require(problem: str | None) -> None:
    if problem:
        raise APIError(ErrorCode.DISCOUNT_INVALID, problem, 400)
