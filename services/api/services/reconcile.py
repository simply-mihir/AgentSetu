"""
A safety net for missed webhooks: regularly ask the provider about unpaid orders.

Without it, an order stays "Awaiting payment" after the buyer has paid, if the
webhook is lost and the buyer closes the page before returning to the app.
Every worker may run this. The order is locked and checked again before it
changes, so checking twice has no further effect.
"""
import logging
import threading
from datetime import datetime, timedelta

from sqlmodel import Session, select

from config import settings
from database import engine
from models.transaction import Transaction, TransactionState
from payments.razorpay_adapter import PaymentStatus, razorpay_adapter
from services.access import lock_transaction
from services.settlement import MESSAGE_AMOUNT, apply_payment_status
from utils.time import utc_now

logger = logging.getLogger(__name__)
S = TransactionState

FINAL = (PaymentStatus.PAID, PaymentStatus.CANCELLED, PaymentStatus.EXPIRED)
SETTLE_TIME = timedelta(minutes=2)    # give the webhook a chance to arrive first
RECENT = timedelta(days=1)            # checked on every run
OLDEST = timedelta(days=30)           # checked every EVERY_NTH run; ignored after this
EVERY_NTH = 12
MAX_FAILURES = 3                      # in a row, then the provider is probably down


def check_open_payments(session: Session, *, max_age: timedelta = OLDEST, now: datetime | None = None) -> int:
    """Settle orders whose payment link was paid or closed, and reopen unclear ones that are still unpaid. Returns how many changed."""
    now = now or utc_now()
    orders = session.exec(
        select(Transaction.transaction_id, Transaction.razorpay_payment_link_id, Transaction.state)
        .where(
            Transaction.state.in_((S.PAYMENT_LINK_CREATED, S.PAYMENT_UNKNOWN)),
            Transaction.razorpay_payment_link_id.is_not(None),
            Transaction.razorpay_payment_link_id.not_like("plink_sim_%"),
            Transaction.created_at > now - max_age,
            Transaction.updated_at < now - SETTLE_TIME,
            # A person has to look at a wrong amount. Asking again changes nothing.
            Transaction.recovery_action.is_distinct_from(MESSAGE_AMOUNT),
        )
        .order_by(Transaction.created_at.desc())
    ).all()
    session.commit()  # no database transaction stays open while we wait for the provider

    settled = failures = 0
    for transaction_id, link_id, state in orders:
        link = razorpay_adapter.fetch_payment_link(link_id)
        if not link.success:
            failures += 1
            if failures >= MAX_FAILURES:
                logger.warning("Payment check stopped early: the provider is not answering")
                break
            continue
        failures = 0
        reopened = link.status == PaymentStatus.CREATED and state == S.PAYMENT_UNKNOWN
        if link.status not in FINAL and not reopened:
            continue
        txn = lock_transaction(session, Transaction.transaction_id == transaction_id)
        before = txn.state if txn else None
        if txn and txn.state in (S.PAYMENT_LINK_CREATED, S.PAYMENT_UNKNOWN):
            apply_payment_status(
                session, txn, link.status, actor="agentsetu", amount_inr=link.amount_inr,
                payment_id=link.payment_id, source={"source": "scheduled_check"},
            )
            settled += txn.state != before
        session.commit()
    if settled:
        logger.info("Payment check settled %s of %s open orders", settled, len(orders))
    return settled


def start_payment_checks() -> threading.Event | None:
    """Check in the background until the returned event is set. None if switched off."""
    minutes = settings.payment_check_minutes
    if minutes <= 0 or not settings.razorpay_configured:
        return None
    stop = threading.Event()

    def loop() -> None:
        run = 0
        # The first check comes soon after a start, to catch up on what was missed while down.
        wait = 30.0
        while not stop.wait(wait):
            try:
                with Session(engine) as session:
                    check_open_payments(session, max_age=RECENT if run % EVERY_NTH else OLDEST)
            except Exception:  # one bad run must not end the checks
                logger.exception("Payment check failed")
            run += 1
            wait = minutes * 60

    threading.Thread(target=loop, name="payment-checks", daemon=True).start()
    logger.info("Checking open payments every %s min", minutes)
    return stop
