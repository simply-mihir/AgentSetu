from fastapi import APIRouter

from routes import (
    agents,
    analytics,
    audit,
    auth,
    basket,
    buyers,
    closing,
    delivery,
    discovery,
    images,
    mcp,
    merchants,
    payments,
    payouts,
    pricing,
    refunds,
    reviews,
    stock_alerts,
    tax,
    team,
    transactions,
    two_step,
    webhooks,
    wishlist,
)

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(two_step.router, prefix="/auth/two-step", tags=["Auth"])
api_router.include_router(merchants.router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(pricing.router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(tax.router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(closing.router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(images.store_router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(images.router, prefix="/images", tags=["Merchants"])
api_router.include_router(stock_alerts.router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(payouts.store_router, prefix="/merchants", tags=["Merchants"])
api_router.include_router(payouts.router, prefix="/payouts", tags=["Payouts"])
api_router.include_router(team.router, tags=["Team"])
api_router.include_router(discovery.router, prefix="/discover", tags=["Discovery"])
api_router.include_router(transactions.router, prefix="/transactions", tags=["Transactions"])
api_router.include_router(basket.router, prefix="/basket", tags=["Basket"])
api_router.include_router(wishlist.router, prefix="/wishlist", tags=["Wishlist"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["Reviews"])
api_router.include_router(payments.router, prefix="/payments", tags=["Payments"])
api_router.include_router(refunds.router, prefix="/refunds", tags=["Refunds"])
api_router.include_router(delivery.router, prefix="/delivery", tags=["Delivery"])
api_router.include_router(buyers.router, prefix="/buyers", tags=["Buyers"])
api_router.include_router(agents.router, prefix="/agents", tags=["Agents"])
api_router.include_router(audit.router, prefix="/audit", tags=["Audit"])
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["Webhooks"])
api_router.include_router(mcp.router, prefix="/mcp", tags=["MCP"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])
