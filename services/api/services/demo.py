"""
A store for one demo visitor, with a month of invented sales behind it.

Its payments carry simulated IDs, so shipping, refunds and payouts work on them even
if the server has Razorpay test keys.
"""
import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlmodel import Session, update

from arm.generator import get_or_generate_arm
from audit.service import audit_service
from config import settings
from models.charges import DiscountCode, StoreCharges
from models.delivery import Delivery, DeliveryStatus
from models.demo_store import DemoStore
from models.merchant import Merchant, Product
from models.merchant_user import MerchantUser, MerchantUserRole
from models.order_line import OrderLine
from models.payout import Payout, PayoutAccount, PayoutStatus
from models.refund import Refund
from models.review import Review
from models.transaction import Transaction, TransactionState
from models.user import BuyerProfile, User, UserRole
from services import payouts, reviews
from utils.crypto import encrypt
from utils.time import utc_now

ALMOST_GONE = 5
NAME = "Chai Junction"
PRODUCTS = [  # id, name, category, price, stock, description
    ("assam-tea", "Assam Breakfast Tea 250g", "tea", 280, 42, "Strong black tea from Assam, made for milk and sugar."),
    ("darjeeling", "Darjeeling First Flush 100g", "tea", 520, 16, "Light spring harvest with a flowery taste. Drink it without milk."),
    ("masala-chai", "Masala Chai Blend 200g", "tea", 240, 58, "Assam tea with cardamom, ginger, cinnamon and clove."),
    ("green-tulsi", "Tulsi Green Tea 100g", "tea", 199, 33, "Green tea with holy basil. Low in caffeine."),
    ("kulhad-set", "Clay Kulhad Cups, Set of 6", "kitchen", 349, 11, "Handmade clay cups that give tea an earthy smell."),
    ("tea-strainer", "Steel Tea Strainer", "kitchen", 129, 4, "Fine double mesh with a wooden handle."),
]
CUSTOMERS = [  # name, address, city, state, PIN
    ("Priya Nair", "14 Marine Drive", "Kochi", "Kerala", "682001"),
    ("Arjun Mehta", "7 Law Garden Road", "Ahmedabad", "Gujarat", "380006"),
    ("Kavya Iyer", "22 Cathedral Road", "Chennai", "Tamil Nadu", "600086"),
]
ORDERS = [  # days ago, product, quantity, customer
    (28, 0, 1, 0), (27, 2, 2, 1), (26, 4, 1, 2), (25, 0, 2, 1), (23, 3, 1, 0), (22, 2, 1, 2), (21, 1, 1, 1), (19, 0, 1, 2),
    (18, 2, 3, 0), (16, 5, 1, 1), (15, 4, 1, 0), (13, 2, 1, 1), (12, 0, 2, 2), (10, 1, 1, 0), (9, 3, 2, 2), (8, 2, 2, 1),
    (6, 0, 1, 0), (5, 4, 2, 1), (4, 2, 1, 2), (3, 1, 1, 0), (2, 0, 3, 2), (1, 2, 2, 0), (0, 4, 1, 1), (0, 2, 1, 2),
]
REVIEWS = [  # product, customer, stars, text, reply
    (0, 0, 5, "Strong and fresh. My morning cup is sorted.", "Thank you, Priya!"),
    (2, 1, 5, "Tastes like the stall near my old college.", ""),
    (4, 2, 4, "Lovely cups. One had a small chip.", ""),
    (1, 1, 4, "Delicate, just as described.", ""),
]
ASKS_FOR_REFUND = 17  # index in ORDERS, delivered and still inside its return period
PAID_OUT_AFTER = 15  # orders this old were part of an earlier payout
SENT_AFTER, ARRIVED_AFTER = 1, 3  # days


def restock(session: Session) -> None:
    """All demo visitors buy from the same starter stores. Without this, those would be sold out one day."""
    stores = json.loads((Path(__file__).parent.parent / "data" / "seed_merchants.json").read_text())
    for store in stores:
        for product in store["products"]:
            session.exec(
                update(Product)
                .where(Product.merchant_id == store["merchant_id"], Product.product_id == product["product_id"],
                       Product.inventory_count < ALMOST_GONE)
                .values(inventory_count=product["inventory_count"])
            )


def create_store(session: Session, owner: User) -> Merchant:
    """The owner is flushed. The caller commits."""
    now = utc_now()
    opened = now - timedelta(days=45)
    merchant = Merchant(
        merchant_id=f"demo-{uuid.uuid4().hex[:12]}", name=NAME, category="tea", created_at=opened,
        description="Loose-leaf teas and the things you need to brew them. A demo store with invented sales.",
        max_autonomous_spend_inr=500, approval_threshold_inr=3000, refund_authority="human_only",
    )
    session.add(merchant)
    session.flush()
    merchant_id = merchant.merchant_id
    session.add(DemoStore(merchant_id=merchant_id, owner_id=owner.user_id))
    session.add(MerchantUser(merchant_id=merchant_id, user_id=owner.user_id, role=MerchantUserRole.OWNER))
    session.add_all(Product(
        product_id=product_id, merchant_id=merchant_id, name=name, category=category, price_inr=price, inventory_count=stock,
        description=description, created_at=opened,
    ) for product_id, name, category, price, stock, description in PRODUCTS)
    session.add(StoreCharges(merchant_id=merchant_id, delivery_fee_inr=40, free_delivery_from_inr=500))
    session.add(DiscountCode(merchant_id=merchant_id, code="CHAI10", percent=10, once_per_buyer=True))

    customers = [User(
        email=f"demo-{uuid.uuid4().hex[:12]}@demo.invalid", display_name=name, role=UserRole.BUYER,
        hashed_password=owner.hashed_password,  # of a password nobody knows
    ) for name, *_ in CUSTOMERS]
    session.add_all(customers)
    session.flush()
    session.add_all(BuyerProfile(user_id=customer.user_id) for customer in customers)

    for number, (days, item, quantity, who) in enumerate(ORDERS):
        ordered = now - timedelta(days=days, hours=2 + number % 5, minutes=number * 7 % 60)
        txn = _paid_order(session, merchant, PRODUCTS[item], quantity, customers[who], ordered)
        _deliver(session, txn, CUSTOMERS[who], ordered, now, owner)
        if number == ASKS_FOR_REFUND:
            reason = "One cup arrived broken."
            amount = PRODUCTS[item][3]
            session.add(Refund(transaction_id=txn.transaction_id, merchant_id=merchant_id, buyer_id=customers[who].user_id,
                               amount_inr=amount, reason=reason, created_at=now - timedelta(hours=1)))
            _event(session, txn, now - timedelta(hours=1), customers[who].user_id, "refund.requested",
                   {"amount_inr": amount}, result=reason)
    session.flush()

    for item, who, stars, comment, reply in REVIEWS:
        session.add(Review(merchant_id=merchant_id, product_id=PRODUCTS[item][0], user_id=customers[who].user_id,
                           rating=stars, comment=comment, reply=reply))
    session.flush()
    for item in {item for item, *_ in REVIEWS}:
        reviews.refresh_rating(session, merchant_id, PRODUCTS[item][0])
    _earlier_payout(session, merchant_id, owner, now)
    get_or_generate_arm(merchant_id, session)  # what AI agents read
    return merchant


def _event(session: Session, txn: Transaction, when: datetime, actor: str, event_type: str, summary: dict | None = None, **more) -> None:
    audit_service.record(session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id, actor=actor,
                         event_type=event_type, input_summary=summary, timestamp=when, flush_only=True, **more)


def _paid_order(session: Session, merchant: Merchant, product: tuple, quantity: int, customer: User, when: datetime) -> Transaction:
    product_id, name, _, price, _, _ = product
    amount = price * quantity
    payment_id = f"pay_sim_{uuid.uuid4().hex[:12]}"
    message = f"{f'{quantity} packs of ' if quantity > 1 else ''}{name.split(' ', 1)[1].lower()} please"
    txn = Transaction(
        buyer_id=customer.user_id, buyer_intent=message, parsed_constraints=json.dumps({"selected_quantity": quantity}),
        merchant_id=merchant.merchant_id, merchant_name=merchant.name, product_id=product_id, product_name=name,
        amount_inr=amount, policy_result="ALLOW", state=TransactionState.RECEIPT_ISSUED, razorpay_payment_id=payment_id,
        razorpay_payment_link_id=f"plink_sim_{uuid.uuid4().hex[:12]}", approved_by=customer.user_id, approved_at=when,
        created_at=when, updated_at=when,
    )
    session.add(txn)
    session.flush()
    session.add(OrderLine(transaction_id=txn.transaction_id, product_id=product_id, name=name, quantity=quantity, unit_price_inr=price))
    payouts.record_fee(session, txn)
    _event(session, txn, when, customer.user_id, "intent.received", {"message": message, "channel": "web"},
           result="parsed", next_state="DRAFT")
    _event(session, txn, when + timedelta(seconds=40), customer.user_id, "product.selected",
           {"product": name, "quantity": quantity, "amount_inr": amount}, result="selected", next_state="PENDING_APPROVAL")
    _event(session, txn, when + timedelta(seconds=95), "razorpay", "payment.status", {"provider_status": "paid", "source": "demo"},
           result="payment_captured", next_state="PAYMENT_SUCCESS", payment_reference=payment_id)
    _event(session, txn, when + timedelta(seconds=96), "agentsetu", "receipt.issued", result="receipt_generated", next_state="RECEIPT_ISSUED")
    return txn


def _deliver(session: Session, txn: Transaction, customer: tuple, ordered: datetime, now: datetime, owner: User) -> None:
    name, line1, city, state, postal_code = customer
    delivery = Delivery(transaction_id=txn.transaction_id, buyer_id=txn.buyer_id or "", recipient_name=name, phone="9000000000",
                        line1=line1, city=city, state=state, postal_code=postal_code, created_at=ordered)
    sent, arrived = ordered + timedelta(days=SENT_AFTER), ordered + timedelta(days=ARRIVED_AFTER)
    if sent < now:
        delivery.status, delivery.shipped_at, delivery.carrier = DeliveryStatus.SHIPPED, sent, "Demo Courier"
        _event(session, txn, sent, owner.user_id, "delivery.shipped", {"carrier": "Demo Courier"})
    if arrived < now:
        delivery.status, delivery.delivered_at = DeliveryStatus.DELIVERED, arrived
        _event(session, txn, arrived, txn.buyer_id or "", "delivery.delivered")
    session.add(delivery)


def _earlier_payout(session: Session, merchant_id: str, owner: User, now: datetime) -> None:
    """The oldest orders were paid out before. The rest follows automatically."""
    account = PayoutAccount(merchant_id=merchant_id, holder_name=NAME, ifsc="DEMO0000001", account_encrypted=encrypt("000000004821"),
                            last4="4821", updated_by=owner.user_id)
    kept = 0
    for days, item, quantity, _ in ORDERS:
        if days >= PAID_OUT_AFTER:
            kept += payouts.after_fee(PRODUCTS[item][3] * quantity)
    when = now - timedelta(days=PAID_OUT_AFTER - SENT_AFTER - min(settings.payout_hold_days, PAID_OUT_AFTER - SENT_AFTER))
    session.add(account)
    session.add(Payout(merchant_id=merchant_id, amount_inr=kept, status=PayoutStatus.PAID, created_by="agentsetu",
                       destination=f"{NAME}, {account.ifsc}, account ending {account.last4}",
                       reference=f"SIM{uuid.uuid4().hex[:10].upper()}", created_at=when, settled_at=when))
