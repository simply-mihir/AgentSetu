"""
Simultaneous requests must not double-spend.

Uses real connections in threads: a temporary SQLite file by default, or the
database in CONCURRENCY_DATABASE_URL (it is created and dropped there).
"""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, func, select

from config import with_driver
from errors import APIError
from models.capability import AuthorizationCapability
from models.charges import DiscountCode
from models.delivery import Delivery
from models.merchant import Merchant, Product
from models.merchant_user import MerchantUser, MerchantUserRole
from models.order_line import BasketItem, OrderLine
from models.payout import Payout, PayoutAccount
from models.refund import Refund
from models.review import ProductRating
from models.tax import StoreTax, TaxDocument
from models.transaction import Transaction, TransactionState
from models.user import BuyerProfile, User, UserRole
from payments.razorpay_adapter import PaymentStatus, RefundResult, razorpay_adapter
from routes.merchants import (
    MerchantImportRequest,
    ProductInput,
    import_merchant,
    save_product,
)
from services import (
    account,
    basket,
    closing,
    order_email,
    payouts,
    purchase,
    reviews,
    settlement,
    stock_alerts,
    team,
    two_step,
)
from services.access import load_transaction
from utils.crypto import encrypt
from utils.time import utc_now


@pytest.fixture
def db(tmp_path):
    url = with_driver(os.environ.get("CONCURRENCY_DATABASE_URL") or f"sqlite:///{tmp_path}/c.db")
    args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=args, pool_size=10)
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        s.add_all([
            User(user_id="buyer", email="b@x.com"),
            User(user_id="owner", email="o@x.com", role=UserRole.MERCHANT_OWNER),
            Merchant(merchant_id="shop", name="Shop", approval_threshold_inr=1500),
        ])
        s.flush()
        s.add_all([
            BuyerProfile(user_id="buyer", daily_limit_inr=1000),
            MerchantUser(merchant_id="shop", user_id="owner", role=MerchantUserRole.OWNER),
            Product(product_id="p", merchant_id="shop", name="P", category="c", price_inr=400, inventory_count=50),
        ])
        s.commit()
    yield engine
    SQLModel.metadata.drop_all(engine)
    engine.dispose()


def new_order(engine) -> str:
    with Session(engine) as s:
        txn = Transaction(buyer_id="buyer", merchant_id="shop", merchant_name="Shop", product_id="p",
                          product_name="P", amount_inr=400, state=TransactionState.PENDING_APPROVAL)
        s.add(txn)
        s.commit()
        return txn.transaction_id


def together(engine, user_id, jobs):
    """Run each job(session, user) in its own thread. Returns results or error codes."""
    barrier = threading.Barrier(len(jobs))

    def run(job):
        with Session(engine) as s:
            user = s.exec(select(User).where(User.user_id == user_id)).one()
            barrier.wait()
            try:
                return job(s, user)
            except APIError as e:
                return e.code
    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(run, jobs))


@pytest.fixture(autouse=True)
def slow_provider(monkeypatch):
    """A realistic delay, so that without locking the requests really do overlap."""
    create = razorpay_adapter.create_payment_link
    monkeypatch.setattr(razorpay_adapter, "create_payment_link", lambda **kw: time.sleep(0.05) or create(**kw))


def test_double_click_creates_one_link(db):
    txn = new_order(db)
    results = together(db, "buyer", [lambda s, u: purchase.create_payment_link(s, u, txn)] * 6)
    assert len({r["payment_link_id"] for r in results}) == 1
    with Session(db) as s:
        assert s.exec(select(func.count()).select_from(AuthorizationCapability)).one() == 1


def test_parallel_orders_respect_the_daily_limit(db):
    orders = [new_order(db) for _ in range(6)]
    results = together(db, "buyer", [lambda s, u, t=t: purchase.create_payment_link(s, u, t) for t in orders])
    assert sum(isinstance(r, dict) for r in results) == 2  # 2 × ₹400 fits in ₹1000, a third does not
    assert results.count("POLICY_BLOCKED") == 4


def test_simultaneous_reports_settle_once(db):
    txn = new_order(db)
    together(db, "buyer", [lambda s, u: purchase.create_payment_link(s, u, txn)])

    def settle(s, u):
        t = load_transaction(s, u, txn, lock=True)
        time.sleep(0.05)
        applied = settlement.apply_payment_status(s, t, PaymentStatus.PAID, actor="razorpay", payment_id="pay_sim_1")
        s.commit()
        return applied
    assert together(db, "buyer", [settle] * 6).count(True) == 1
    with Session(db) as s:
        assert s.exec(select(Product)).one().inventory_count == 49


def test_refund_is_paid_once(db, monkeypatch):
    calls = []

    def pay(*args):
        calls.append(args)
        time.sleep(0.05)
        return RefundResult(success=True, refund_id="r1")
    monkeypatch.setattr(razorpay_adapter, "refund_payment", pay)
    with Session(db) as s:
        s.add(Transaction(transaction_id="t", buyer_id="buyer", merchant_id="shop", product_id="p", amount_inr=400,
                          state=TransactionState.RECEIPT_ISSUED, razorpay_payment_id="pay_1"))
        s.flush()
        s.add(Refund(refund_id="r", transaction_id="t", merchant_id="shop", buyer_id="buyer", amount_inr=400))
        s.commit()
    results = together(db, "owner", [lambda s, u: settlement.decide_refund(s, u, "r", accept=True)] * 5)
    assert len(calls) == 1
    assert results.count("REFUND_EXISTS") == 4


def test_two_people_importing_the_same_new_store_get_one_owner(db):
    with Session(db) as s:
        s.add(User(user_id="rival", email="r@x.com", role=UserRole.MERCHANT_OWNER))
        s.commit()
    request = MerchantImportRequest(merchant_id="new", merchant_name="New", products=[])
    barrier = threading.Barrier(2)

    def run(user_id):
        with Session(db) as s:
            user = s.exec(select(User).where(User.user_id == user_id)).one()
            barrier.wait()
            try:
                return import_merchant(request, s, user)["success"]
            except HTTPException as e:  # also the base of APIError
                return e.status_code

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(run, ["owner", "rival"]))
    assert True in results
    assert set(results) <= {True, 403, 409}
    with Session(db) as s:
        assert len(s.exec(select(MerchantUser).where(MerchantUser.merchant_id == "new")).all()) == 1


def test_adding_the_same_new_product_twice_saves_it_once(db):
    product = ProductInput(product_id="new", name="New", category="c", price_inr=10)
    results = together(db, "owner", [lambda s, u: save_product("shop", "new", product, s, u)] * 4)
    assert any(isinstance(r, dict) for r in results)
    assert all(isinstance(r, dict) or r == "CONFLICT" for r in results)
    with Session(db) as s:
        assert len(s.exec(select(Product).where(Product.product_id == "new")).all()) == 1


@pytest.mark.parametrize("attempt", range(3))
def test_an_account_is_not_deleted_while_it_buys(db, attempt):
    """Either the purchase is refused, or the deletion is. A deleted account never has an open link."""
    txn = new_order(db)
    results = together(db, "buyer", [
        lambda s, u: purchase.create_payment_link(s, u, txn),
        lambda s, u: account.delete_account(s, u, "x") or "deleted",
    ])
    with Session(db) as s:
        paying = s.exec(select(Transaction)).one().state == TransactionState.PAYMENT_LINK_CREATED
        deleted = s.exec(select(User).where(User.user_id == "buyer")).one().email != "b@x.com"
    assert paying != deleted, results


def test_a_store_keeps_exactly_one_owner(db):
    with Session(db) as s:
        s.add_all([User(user_id=name, email=f"{name}@x.com") for name in ("ann", "bob")])
        s.flush()
        s.add_all([MerchantUser(merchant_id="shop", user_id=name, role=MerchantUserRole.ADMIN) for name in ("ann", "bob")])
        s.commit()
    together(db, "owner", [lambda s, u, name=name: team.make_owner(s, u, "shop", name) for name in ("ann", "bob")])
    with Session(db) as s:
        roles = s.exec(select(MerchantUser.role)).all()
    assert sorted(roles) == ["ADMIN", "ADMIN", "OWNER"]


def test_double_click_orders_a_basket_once(db):
    with Session(db) as s:
        s.add(BasketItem(user_id="buyer", merchant_id="shop", product_id="p", quantity=1))
        s.commit()
    results = together(db, "buyer", [lambda s, u: basket.check_out(s, u, "shop")] * 4)
    assert sum(isinstance(r, dict) for r in results) == 1, results
    with Session(db) as s:
        assert s.exec(select(func.count(Transaction.id))).one() == 1


def test_orders_that_share_products_do_not_block_each_other(db):
    """Their products are listed in opposite sequence, which deadlocks unless stock changes in a fixed one."""
    with Session(db) as s:
        s.add(Product(product_id="q", merchant_id="shop", name="Q", category="c", price_inr=1, inventory_count=50))
        s.commit()
    orders = []
    for i in range(8):
        txn = new_order(db)
        with Session(db) as s:
            s.add_all([OrderLine(transaction_id=txn, product_id=p, name=p, quantity=1, unit_price_inr=1)
                       for p in ("pq" if i % 2 else "qp")])
            s.commit()
        orders.append(txn)

    def sell(txn):
        def job(s, u):
            settlement._change_stock(s, s.exec(select(Transaction).where(Transaction.transaction_id == txn)).one(), -1)
            s.commit()
            return "sold"
        return job
    assert together(db, "buyer", [sell(txn) for txn in orders]) == ["sold"] * 8
    with Session(db) as s:
        assert set(s.exec(select(Product.inventory_count)).all()) == {42}


def test_the_last_use_of_a_code_goes_to_one_order(db):
    with Session(db) as s:
        s.add_all([DiscountCode(merchant_id="shop", code="ONE", percent=50, max_uses=1)]
                  + [User(user_id=f"b{i}", email=f"b{i}@x.com") for i in range(4)])
        s.commit()
        orders = [purchase.start_order(s, s.exec(select(User).where(User.user_id == f"b{i}")).one(), "shop", [("p", 1)],
                                       discount_code="ONE")["transaction_id"] for i in range(4)]
    jobs = [lambda s, _, i=i: purchase.create_payment_link(
        s, s.exec(select(User).where(User.user_id == f"b{i}")).one(), orders[i]) for i in range(4)]
    results = together(db, "buyer", jobs)
    assert sum(isinstance(r, dict) for r in results) == 1 and results.count("PRICE_CHANGED") == 3, results


def test_invoice_numbers_are_never_shared_or_skipped(db):
    with Session(db) as s:
        s.add(StoreTax(merchant_id="shop", gstin="27AAPFU0939F1ZV", legal_name="Shop", address="Mumbai", default_rate_bp=1800))
        s.commit()
    orders = [new_order(db) for _ in range(6)]
    with Session(db) as s:
        for txn in s.exec(select(Transaction)).all():
            txn.state = TransactionState.PAYMENT_LINK_CREATED
        s.commit()

    def settle(transaction_id):
        def job(s, u):
            txn = load_transaction(s, u, transaction_id, lock=True)
            settlement.apply_payment_status(s, txn, PaymentStatus.PAID, actor="test", amount_inr=400, payment_id=f"pay_{transaction_id}")
            s.commit()
            return "paid"
        return job
    assert together(db, "buyer", [settle(txn) for txn in orders]) == ["paid"] * 6
    with Session(db) as s:
        assert sorted(s.exec(select(TaxDocument.serial)).all()) == [1, 2, 3, 4, 5, 6]


def test_the_same_money_is_paid_out_once(db):
    with Session(db) as s:
        s.add(PayoutAccount(merchant_id="shop", holder_name="Shop", ifsc="TEST0000001", account_encrypted=encrypt("000011112222"),
                            last4="2222", updated_by="owner"))
        s.commit()
    order = new_order(db)
    with Session(db) as s:
        txn = s.exec(select(Transaction).where(Transaction.transaction_id == order)).one()
        txn.state, txn.created_at = TransactionState.RECEIPT_ISSUED, utc_now() - timedelta(days=30)
        s.commit()

    def start_and_finish(s, u):
        payout = payouts.start(s, u, "shop")
        return payouts.settle(s, payout["payout_id"], "PAID", "UTR12345")["status"]
    results = together(db, "owner", [start_and_finish] * 5)
    assert results.count("PAID") == 1 and set(results) <= {"PAID", "CONFLICT", "INVALID_STATE"}
    with Session(db) as s:
        assert [p.amount_inr for p in s.exec(select(Payout)).all()] == [400]


def test_reviews_at_the_same_moment_all_count(db):
    with Session(db) as s:
        s.add_all([User(user_id=f"u{i}", email=f"u{i}@x.com") for i in range(5)])
        s.flush()
        for i in range(5):
            s.add(Transaction(transaction_id=f"t{i}", buyer_id=f"u{i}", merchant_id="shop", product_id="p", product_name="P",
                              amount_inr=400, state=TransactionState.RECEIPT_ISSUED))
        s.flush()
        for i in range(5):
            s.add(Delivery(transaction_id=f"t{i}", buyer_id=f"u{i}", recipient_name="A", phone="9", line1="1", city="C",
                           state="Goa", postal_code="403001", status="DELIVERED"))
        s.commit()

    def write(n):
        def job(s, _):
            author = s.exec(select(User).where(User.user_id == f"u{n}")).one()
            return reviews.write(s, author, "shop", "p", n + 1, "")["rating"]
        return job
    assert sorted(together(db, "buyer", [write(n) for n in range(5)])) == [1, 2, 3, 4, 5]
    with Session(db) as s:
        rating = s.exec(select(ProductRating)).one()
        assert (rating.review_count, rating.average) == (5, 3.0)


def test_a_sign_in_code_works_once_at_the_same_moment(db, monkeypatch):
    monkeypatch.setattr(two_step, "time", SimpleNamespace(time=lambda: 1_900_000_000))
    with Session(db) as s:
        user = s.exec(select(User).where(User.user_id == "buyer")).one()
        secret = two_step.start(s, user)["secret"]
        code = two_step.totp(secret, 1_900_000_000 // 30)
        recovery = two_step.confirm(s, user, two_step.totp(secret, 1_900_000_000 // 30 - 1))[0]

    def sign_in(typed):
        return lambda s, u: two_step.check_sign_in(s, u, typed) or s.commit() or "in"

    for typed in (code, recovery):
        assert sorted(together(db, "buyer", [sign_in(typed)] * 5)) == ["INVALID_CODE"] * 4 + ["in"]


def test_simultaneous_sales_send_one_low_stock_email(db, monkeypatch):
    sent = []
    monkeypatch.setattr(stock_alerts.settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(order_email, "stock_low", lambda session, merchant_id, products: sent.append(products))
    with Session(db) as s:
        s.exec(select(Product).where(Product.product_id == "p")).one().inventory_count = 9
        s.commit()
    orders = [new_order(db) for _ in range(6)]

    def sell(transaction_id):
        def job(s, u):
            txn = s.exec(select(Transaction).where(Transaction.transaction_id == transaction_id)).one()
            settlement._change_stock(s, txn, -1)
            stock_alerts.after_sale(s, txn)
            s.commit()
        return job
    together(db, "buyer", [sell(txn) for txn in orders])
    assert sent == [[("P", 5)]]


def test_a_store_does_not_close_while_someone_pays(db):
    txn = new_order(db)
    with Session(db) as s:
        owner = s.exec(select(User).where(User.user_id == "owner")).one()
        s.expunge(owner)
    paying, closed = together(db, "buyer", [
        lambda s, u: purchase.create_payment_link(s, u, txn),
        lambda s, u: closing.close(s, owner, "shop") or "closed",
    ])
    with Session(db) as s:
        state = s.exec(select(Transaction)).one().state
    if closed == "closed":
        assert not isinstance(paying, dict) and state != TransactionState.PAYMENT_LINK_CREATED
    else:
        assert closed == "STORE_IN_USE" and state == TransactionState.PAYMENT_LINK_CREATED


def test_events_recorded_at_the_same_moment_form_one_chain(db):
    from audit import seals
    from audit.service import audit_service
    txn = new_order(db)
    results = together(db, "buyer", [lambda s, u: audit_service.record(
        s, transaction_id=txn, correlation_id="c", actor="buyer", event_type="test").event_type] * 8)
    assert results == ["test"] * 8
    with Session(db) as s:
        result = seals.check(s, txn)
        assert (result["status"], result["sealed"]) == ("intact", 8)


def test_a_store_is_paid_automatically_once(db):
    with Session(db) as s:
        s.add(PayoutAccount(merchant_id="shop", holder_name="Shop", ifsc="TEST0000001", account_encrypted=encrypt("000011112222"),
                            last4="2222", updated_by="owner"))
        s.commit()
    order = new_order(db)
    with Session(db) as s:
        txn = s.exec(select(Transaction).where(Transaction.transaction_id == order)).one()
        txn.state, txn.created_at = TransactionState.RECEIPT_ISSUED, utc_now() - timedelta(days=30)
        s.commit()
    assert sum(together(db, "owner", [lambda s, u: payouts.pay_everyone(s)] * 6)) == 1
    with Session(db) as s:
        assert [p.amount_inr for p in s.exec(select(Payout)).all()] == [400]
