"""
N11: Merchant Analytics & Visibility Score endpoints.

Provides merchants with actionable insights:
  - Transaction stats (volume, success rate, revenue)
  - Visibility score with transparent breakdown
  - Time-series transaction data

All data is scoped to the authenticated merchant owner's merchants.
Identity is ALWAYS derived from auth context — never from client-supplied merchant_id.
"""
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, func, select

from auth.dependencies import get_current_user, get_merchant_access
from database import get_session
from errors import APIError, ErrorCode
from models.merchant import Merchant
from models.refund import Refund, RefundStatus
from models.transaction import Transaction, TransactionState
from models.user import User
from services.lines import lines_for
from services.visibility_score import compute_visibility_score
from utils.time import start_of_day_utc, to_ist, utc_now

router = APIRouter()


SUCCESS_STATES = [TransactionState.PAYMENT_SUCCESS, TransactionState.RECEIPT_ISSUED]
# A failed payment moves straight on to RECOVERY_PROPOSED.
FAILED_STATES = [TransactionState.PAYMENT_FAILED, TransactionState.RECOVERY_PROPOSED]


def _verify_merchant_access(user: User, merchant_id: str, session: Session) -> Merchant:
    """Any member of the merchant, or a platform admin."""
    get_merchant_access(merchant_id, user, session)
    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == merchant_id)).first()
    if not merchant:
        raise APIError(ErrorCode.NOT_FOUND, "Merchant not found.", 404)
    return merchant


@router.get("/{merchant_id}/overview", summary="Merchant analytics overview")
def analytics_overview(
    merchant_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Transaction stats + visibility score for a merchant.
    Identity derived from auth context — merchant_id verified against user's memberships."""
    merchant = _verify_merchant_access(user, merchant_id, session)
    now = utc_now()

    # ── Transaction stats (last 30 days) ──────────────────────────────────────
    cutoff_30d = now - timedelta(days=30)
    cutoff_7d = now - timedelta(days=7)

    # Total transactions
    total_30d = session.exec(
        select(func.count(Transaction.id)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff_30d,
        )
    ).one()

    total_7d = session.exec(
        select(func.count(Transaction.id)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff_7d,
        )
    ).one()

    # Successful transactions
    success_30d = session.exec(
        select(func.count(Transaction.id)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff_30d,
            Transaction.state.in_(SUCCESS_STATES),
        )
    ).one()

    # Revenue (sum of amount_inr for successful txns)
    revenue_30d = session.exec(
        select(func.coalesce(func.sum(Transaction.amount_inr), 0)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff_30d,
            Transaction.state.in_(SUCCESS_STATES),
        )
    ).one()

    # Failed transactions
    failed_30d = session.exec(
        select(func.count(Transaction.id)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff_30d,
            Transaction.state.in_(FAILED_STATES),
        )
    ).one()

    # Cancelled transactions
    cancelled_30d = session.exec(
        select(func.count(Transaction.id)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff_30d,
            Transaction.state == TransactionState.CANCELLED,
        )
    ).one()

    success_rate = round(success_30d / total_30d * 100, 1) if total_30d > 0 else 0.0

    refunded_30d = session.exec(
        select(func.coalesce(func.sum(Refund.amount_inr), 0)).where(
            Refund.merchant_id == merchant_id,
            # Money for a closed order was never counted as revenue.
            Refund.transaction_id == Transaction.transaction_id, Transaction.state.in_(SUCCESS_STATES),
            Refund.updated_at >= cutoff_30d,
            Refund.status == RefundStatus.PROCESSED,
        )
    ).one()
    refunds_waiting = session.exec(
        select(func.count(Refund.id)).where(
            Refund.merchant_id == merchant_id, Refund.status == RefundStatus.REQUESTED,
        )
    ).one()

    # ── Visibility score ──────────────────────────────────────────────────────
    score = compute_visibility_score(merchant_id, session)

    return {
        "merchant_id": merchant_id,
        "merchant_name": merchant.name,
        "period": "last_30_days",
        "transactions": {
            "total_30d": total_30d,
            "total_7d": total_7d,
            "successful_30d": success_30d,
            "failed_30d": failed_30d,
            "cancelled_30d": cancelled_30d,
            "success_rate_pct": success_rate,
        },
        "revenue": {
            "total_30d_inr": revenue_30d,
            "total_30d_display": f"₹{revenue_30d:,}",
            "refunded_30d_inr": refunded_30d,
            "net_30d_inr": revenue_30d - refunded_30d,
        },
        "refunds_waiting": refunds_waiting,
        "visibility_score": score.to_dict(),
    }


@router.get("/{merchant_id}/visibility", summary="Visibility score with improvement tips")
def visibility_score(
    merchant_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Detailed visibility score breakdown with actionable tips."""
    _verify_merchant_access(user, merchant_id, session)
    score = compute_visibility_score(merchant_id, session)
    return score.to_dict()


@router.get("/{merchant_id}/transactions/breakdown", summary="Transaction state breakdown")
def transaction_breakdown(
    merchant_id: str,
    days: int = 30,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Count of transactions by state for the given period."""
    _verify_merchant_access(user, merchant_id, session)
    days = min(max(days, 1), 90)  # clamp to 1–90

    cutoff = utc_now() - timedelta(days=days)

    # Group by state
    results = session.exec(
        select(Transaction.state, func.count(Transaction.id)).where(
            Transaction.merchant_id == merchant_id,
            Transaction.created_at >= cutoff,
        ).group_by(Transaction.state)
    ).all()

    breakdown = {state.value: 0 for state in TransactionState}
    for state, count in results:
        breakdown[state] = count

    return {
        "merchant_id": merchant_id,
        "period_days": days,
        "breakdown": breakdown,
        "total": sum(breakdown.values()),
    }


@router.get("/{merchant_id}/timeseries", summary="Daily orders and revenue, with top products")
def timeseries(
    merchant_id: str,
    days: int = Query(30, ge=1, le=90),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Days are Indian calendar days. Days without orders are included as zeros."""
    _verify_merchant_access(user, merchant_id, session)
    start = start_of_day_utc() - timedelta(days=days - 1)
    rows = session.exec(
        select(Transaction).where(Transaction.merchant_id == merchant_id, Transaction.created_at >= start)
    ).all()
    lines = lines_for(session, [t for t in rows if t.state in SUCCESS_STATES])

    series = {
        (to_ist(start) + timedelta(days=i)).date().isoformat(): {"orders": 0, "paid": 0, "revenue_inr": 0}
        for i in range(days)
    }
    products: dict[str, dict] = {}
    for txn in rows:
        day = series.get(to_ist(txn.created_at).date().isoformat())
        if day is None:
            continue
        day["orders"] += 1
        if txn.state in SUCCESS_STATES:
            day["paid"] += 1
            day["revenue_inr"] += txn.amount_inr or 0
            for line in lines[txn.transaction_id]:
                product = products.setdefault(line.name or "Unknown", {"orders": 0, "revenue_inr": 0})
                product["orders"] += 1
                product["revenue_inr"] += line.unit_price_inr * line.quantity
    top = sorted(products.items(), key=lambda item: item[1]["revenue_inr"], reverse=True)[:5]
    return {
        "merchant_id": merchant_id,
        "period_days": days,
        "series": [{"date": date, **values} for date, values in series.items()],
        "top_products": [{"name": name, **values} for name, values in top],
    }
