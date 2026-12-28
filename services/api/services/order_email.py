"""
Emails about orders: receipts, new sales, shipping and refund decisions.

They go only to confirmed addresses. A mistyped address would otherwise send
someone's purchases to a stranger.
"""
from sqlmodel import Session, select

from config import settings
from models.delivery import Delivery
from models.merchant import Merchant
from models.merchant_user import MerchantUser, MerchantUserRole
from models.payout import Payout
from models.refund import Refund
from models.transaction import Transaction
from models.user import User, UserRole, UserStatus
from services.mailer import queue_email


def _inr(amount: int | None) -> str:
    """₹1,23,456: the last three digits, then pairs."""
    digits = str(amount or 0)
    head, tail = digits[:-3], digits[-3:]
    groups = [tail]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join(groups)


def _send(session: Session, users: list[User], subject: str, paragraphs: list[str], label: str, page: str) -> None:
    for user in users:
        if user.email_verified and user.status == UserStatus.ACTIVE:
            queue_email(session, user.email, subject, [f"Hi {user.display_name},", *paragraphs],
                        (label, f"{settings.effective_frontend_url}{page}"))


def _buyer(session: Session, txn: Transaction) -> list[User]:
    return list(session.exec(select(User).where(User.user_id == txn.buyer_id)).all())


def _managers(session: Session, merchant_id: str | None) -> list[User]:
    """The people who decide about the store and its money. Once it closed for good, that is the platform."""
    managers = session.exec(
        select(User).join(MerchantUser, MerchantUser.user_id == User.user_id).where(
            MerchantUser.merchant_id == merchant_id,
            MerchantUser.role.in_((MerchantUserRole.OWNER, MerchantUserRole.ADMIN)),
        )
    ).all()
    return list(managers or session.exec(select(User).where(User.role == UserRole.PLATFORM_ADMIN)).all())


def store_closed(session: Session, merchant_id: str) -> None:
    """Before the team loses its access."""
    if not settings.email_configured:
        return
    name = session.exec(select(Merchant.name).where(Merchant.merchant_id == merchant_id)).one()
    _send(session, _managers(session, merchant_id), f"{name} is closed", [
        f"{name} was closed for good. Its catalog and bank account were removed, and nobody can order from it.",
        "Orders and invoices are kept for buyers and the tax office.",
    ], "Open AgentSetu", "/merchant")


def order_paid(session: Session, txn: Transaction, items: list[str], in_stock: bool = True) -> None:
    """`items` are written out, such as '2 × Honey'."""
    if not settings.email_configured:
        return
    item, total = ", ".join(items), _inr(txn.amount_inr)
    short = items[0] if len(items) == 1 else txn.product_name
    _send(session, _buyer(session, txn), f"Your receipt: {txn.product_name}", [
        f"Thank you for your order from {txn.merchant_name}.",
        f"{item}: {total}, paid.",
        f"Order {txn.transaction_id}",
    ], "View receipt", f"/buyer/receipt?txn={txn.transaction_id}")
    _send(session, _managers(session, txn.merchant_id), f"New order: {short}", [
        f"{txn.merchant_name} sold {item} for {total}.",
        *([] if in_stock else ["You had fewer than that in stock. If you cannot send it, please refund the buyer."]),
        "The delivery address is on your orders page.",
        f"Order {txn.transaction_id}",
    ], "Open orders", "/merchant/orders")


def stock_low(session: Session, merchant_id: str, products: list[tuple[str, int]]) -> None:
    """`products` are names and how many are left."""
    name, left = products[0]
    subject = "Running low: several products" if len(products) > 1 else f"{'Running low' if left else 'Sold out'}: {name}"
    _send(session, _managers(session, merchant_id), subject, [
        *(f"{name}: {left} left." if left else f"{name}: sold out. Buyers cannot find it until you add stock." for name, left in products),
        "You can change when you get this email on your products page.",
    ], "Open products", "/merchant/products")


def paid_after_closing(session: Session, txn: Transaction, refund: Refund) -> None:
    if not settings.email_configured:
        return
    amount, order = _inr(refund.amount_inr), f"Order {txn.transaction_id}"
    _send(session, _managers(session, txn.merchant_id), f"Payment for a closed order: {txn.product_name}", [
        f"{amount} arrived for {txn.product_name} after the order was closed. Please refund it.",
        order,
    ], "Refund it", "/merchant/orders")
    _send(session, _buyer(session, txn), f"Your payment came too late: {txn.product_name}", [
        f"Your payment of {amount} arrived after your order was closed, so nothing will be sent.",
        f"We have asked {txn.merchant_name} to refund you.",
        order,
    ], "Your orders", "/buyer/orders")


def order_shipped(session: Session, txn: Transaction, delivery: Delivery) -> None:
    if not settings.email_configured:
        return
    how = f" with {delivery.carrier}" if delivery.carrier else ""
    number = f" Tracking number: {delivery.tracking_number}." if delivery.tracking_number else ""
    _send(session, _buyer(session, txn), f"On its way: {txn.product_name}", [
        f"{txn.merchant_name} sent your order{how}.{number}",
        f"Order {txn.transaction_id}",
    ], "Follow your order", f"/buyer/receipt?txn={txn.transaction_id}")


def refund_changed(session: Session, txn: Transaction, refund: Refund, event: str) -> None:
    """`event` is the audit event that was just recorded for this refund."""
    if not settings.email_configured:
        return
    part = f" of the {_inr(txn.amount_inr)} paid" if refund.amount_inr < (txn.amount_inr or 0) else ""
    amount, receipt = _inr(refund.amount_inr) + part, f"/buyer/receipt?txn={txn.transaction_id}"
    note = [f"Note from the store: {refund.decision_note}"] if refund.decision_note else []
    order = f"Order {txn.transaction_id}"
    if event == "refund.requested":
        _send(session, _managers(session, txn.merchant_id), f"Refund requested: {txn.product_name}", [
            f"A buyer wants money back for {txn.product_name}: {amount}.",
            f"Their reason: {refund.reason}" if refund.reason else "They gave no reason.",
            order,
        ], "Decide", "/merchant/orders")
    elif event == "refund.failed":
        _send(session, _managers(session, txn.merchant_id), f"Refund failed: {txn.product_name}", [
            f"The payment provider could not refund {amount} for {txn.product_name}, so the buyer has not been paid.",
            "You can try again on your orders page.",
            order,
        ], "Try again", "/merchant/orders")
    elif event == "refund.processed":
        _send(session, _buyer(session, txn), f"Refunded: {txn.product_name}", [
            f"{txn.merchant_name} refunded {amount} for {txn.product_name}.",
            "Banks usually take 5 to 7 working days to show it.",
            *note, order,
        ], "View receipt", receipt)
    elif event == "refund.rejected":
        _send(session, _buyer(session, txn), f"Refund declined: {txn.product_name}", [
            f"{txn.merchant_name} declined your refund for {txn.product_name}: {amount}.",
            *note, order,
        ], "View receipt", receipt)


def payout_account_changed(session: Session, merchant_id: str, last4: str) -> None:
    """Everyone who manages the store hears of it, in case someone got into the owner's account."""
    if not settings.email_configured:
        return
    _send(session, _managers(session, merchant_id), "Your store's bank account was changed", [
        f"Payouts for your store now go to the bank account ending in {last4}.",
        "If the owner did not do this, change the password at once and tell us.",
    ], "Check it", "/merchant/payouts")


def payout_sent(session: Session, payout: Payout) -> None:
    if not settings.email_configured:
        return
    _send(session, _managers(session, payout.merchant_id), f"{_inr(payout.amount_inr)} is on its way to you", [
        f"We transferred {_inr(payout.amount_inr)} to {payout.destination}.",
        f"Bank reference: {payout.reference}",
    ], "See your payouts", "/merchant/payouts")
