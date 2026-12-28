"""Discovery routes — search merchants and products by agent constraints."""
from fastapi import APIRouter, Depends, Query, Request
from sqlmodel import Session, select

from database import get_session
from models.merchant import Merchant, Product
from services.catalog import search_products
from utils.numbers import MAX_NUMBER
from utils.rate_limit import limiter

router = APIRouter()


@router.get("/", summary="Search merchants/products by constraints")
@limiter.limit("60/minute")
def discover(
    request: Request,
    category: str | None = Query(None, description="Product category"),
    max_price: int | None = Query(None, ge=0, description="Maximum price in INR"),
    delivery_sla: int | None = Query(None, ge=0, description="Max delivery days"),
    keyword: str | None = Query(None, max_length=100, description="Product keyword search"),
    merchant_id: str | None = Query(None, description="Filter by merchant"),
    limit: int = Query(50, ge=1, le=200, description="Max results to return"),
    offset: int = Query(0, ge=0, le=MAX_NUMBER, description="Offset for pagination"),
    session: Session = Depends(get_session),
):
    """Deterministic filtering: every product returned matches all the constraints."""
    results = search_products(
        session, category=category, max_price=max_price, delivery_sla=delivery_sla,
        keyword=keyword, merchant_id=merchant_id,
    )
    page = results[offset:offset + limit]
    return {
        "count": len(page),
        "total": len(results),
        "offset": offset,
        "limit": limit,
        "results": page,
        "filters_applied": {
            "category": category,
            "max_price": max_price,
            "delivery_sla": delivery_sla,
            "keyword": keyword,
        },
    }


@router.get("/categories", summary="List all available categories")
def list_categories(session: Session = Depends(get_session)):
    """Categories with at least one product that can be bought now."""
    return {"categories": sorted(session.exec(
        select(Product.category).distinct()
        .where(Product.merchant_id == Merchant.merchant_id, Merchant.is_active.is_(True))
        .where(Product.availability.is_(True), Product.inventory_count > 0)
    ).all())}
