"""
Merchant onboarding, catalog, ARM manifest and policy routes.

SECURITY:
- Every change requires an owner or admin of that merchant.
- GET / , GET /{merchant_id} and GET /{merchant_id}/arm are the public catalog.
"""
import json
from contextlib import contextmanager

from fastapi import APIRouter, Depends, Query
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from arm.generator import get_or_generate_arm
from arm.schema import (
    MerchantImportRequest,
    MerchantUpdateRequest,
    PolicyUpdateRequest,
    ProductInput,
)
from auth.dependencies import assert_merchant_owner_or_admin, get_current_user
from database import get_session
from errors import APIError, ErrorCode
from models.merchant import Merchant, Product
from models.merchant_user import MerchantUser, MerchantUserRole
from models.product_option import ProductOption
from models.tax import ProductTax
from models.user import User, UserRole
from services import closing, tax
from services.catalog import shown_to
from services.options import forget_option, option_fields, options_of, save_option
from utils.numbers import MAX_NUMBER
from utils.time import iso_utc, utc_now

router = APIRouter()


def _get_merchant(session: Session, merchant_id: str) -> Merchant:
    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == merchant_id)).first()
    if not merchant:
        raise APIError(ErrorCode.MERCHANT_NOT_FOUND, "Merchant not found.", 404)
    return merchant


def _get_managed_merchant(session: Session, merchant_id: str, user: User) -> Merchant:
    merchant = _get_merchant(session, merchant_id)
    assert_merchant_owner_or_admin(merchant_id, user, session)
    closing.require_not_closed(session, merchant_id)  # platform admins still have access
    return merchant


def _get_product(session: Session, merchant_id: str, product_id: str) -> Product | None:
    return session.exec(
        select(Product).where(Product.product_id == product_id, Product.merchant_id == merchant_id)
    ).first()


def _product_out(p: Product, option: ProductOption | None, product_tax: ProductTax | None = None) -> dict:
    return {
        "product_id": p.product_id,
        "name": p.name,
        "category": p.category,
        "price_inr": p.price_inr,
        "inventory_count": p.inventory_count,
        "availability": p.availability,
        "delivery_sla_days": [p.delivery_sla_days_min, p.delivery_sla_days_max],
        "return_policy": p.return_policy,
        "merchant_rating": p.merchant_rating,
        "description": p.description,
        "image_url": p.image_url,
        **option_fields(option),
        **tax.product_fields(product_tax),
    }


def _merchant_out(m: Merchant) -> dict:
    return {
        "merchant_id": m.merchant_id,
        "name": m.name,
        "currency": m.currency,
        "description": m.description,
        "category": m.category,
        "logo_url": m.logo_url,
        "max_autonomous_spend_inr": m.max_autonomous_spend_inr,
        "approval_threshold_inr": m.approval_threshold_inr,
        "restricted_categories": m.get_restricted_categories(),
        "refund_authority": m.refund_authority,
        "is_active": m.is_active,
    }


@contextmanager
def _one_at_a_time(session: Session):
    """Two people adding the same new store or product: the second is told to try again, which then updates it."""
    try:
        yield
    except IntegrityError:
        session.rollback()
        raise APIError(ErrorCode.CONFLICT, "Someone saved the same item at the same moment. Try again.", 409) from None


def _save_product(session: Session, merchant_id: str, data: ProductInput, user: User) -> Product:
    """Create or update. On an update, fields left out keep their current value."""
    product = _get_product(session, merchant_id, data.product_id)
    fields = data.model_dump(exclude_unset=product is not None)
    if user.role != UserRole.PLATFORM_ADMIN:
        fields.pop("merchant_rating", None)  # ratings affect ranking, so merchants can't set their own
    if "group_id" in fields or "options" in fields:
        save_option(session, merchant_id, data.product_id, data.group_id, data.options)
        fields.pop("group_id", None), fields.pop("options", None)
    if tax_changes := {name: fields.pop(name) for name in ("gst_percent", "hsn_code") if name in fields}:
        tax.save_product_tax(session, merchant_id, data.product_id, tax_changes)
    if delivery := fields.pop("delivery_sla_days", None):
        fields["delivery_sla_days_min"], fields["delivery_sla_days_max"] = delivery
    if product is None:
        product = Product(merchant_id=merchant_id, **fields)
    else:
        for name, value in fields.items():
            setattr(product, name, value)
        product.updated_at = utc_now()
    session.add(product)
    return product


@router.post("/import", summary="Import merchant catalog and generate ARM")
def import_merchant(
    request: MerchantImportRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """
    Create or update a merchant and its catalog. Invalid products are skipped and
    listed in `errors`; the rest are saved. Whoever creates a merchant owns it.
    """
    if user.role not in (UserRole.MERCHANT_OWNER, UserRole.MERCHANT_ADMIN, UserRole.PLATFORM_ADMIN):
        raise APIError(ErrorCode.FORBIDDEN, "Only merchant owners and admins can import catalogs.", 403)

    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == request.merchant_id)).first()
    if merchant:
        assert_merchant_owner_or_admin(request.merchant_id, user, session)
        closing.require_not_closed(session, request.merchant_id)
    else:
        merchant = Merchant(merchant_id=request.merchant_id, name=request.merchant_name)
        session.add(merchant)
        with _one_at_a_time(session):
            session.flush()
        if user.role != UserRole.PLATFORM_ADMIN:
            session.add(MerchantUser(
                merchant_id=merchant.merchant_id, user_id=user.user_id, role=MerchantUserRole.OWNER,
            ))

    merchant.name = request.merchant_name
    merchant.currency = request.currency
    merchant.description = request.description
    merchant.category = request.category
    merchant.logo_url = request.logo_url or merchant.logo_url
    if request.max_autonomous_spend_inr is not None:
        merchant.max_autonomous_spend_inr = request.max_autonomous_spend_inr
    if request.approval_threshold_inr is not None:
        merchant.approval_threshold_inr = request.approval_threshold_inr
    if request.restricted_categories is not None:
        merchant.restricted_categories = json.dumps(request.restricted_categories)
    if merchant.approval_threshold_inr < merchant.max_autonomous_spend_inr:
        raise APIError(
            ErrorCode.VALIDATION, "approval_threshold_inr must be at least max_autonomous_spend_inr.", 422,
        )
    merchant.updated_at = utc_now()

    imported, errors = 0, []
    for row in request.products:
        try:
            _save_product(session, merchant.merchant_id, ProductInput.model_validate(row), user)
            with _one_at_a_time(session):
                session.flush()
            imported += 1
        except ValidationError as e:
            errors.append({
                "product_id": str(row.get("product_id", "?"))[:64],
                "error": "; ".join(f"{'.'.join(map(str, d['loc'])) or 'product'}: {d['msg']}" for d in e.errors()),
            })
        except APIError as e:
            if e.status_code != 422:
                raise
            errors.append({"product_id": str(row.get("product_id", "?"))[:64], "error": e.message})
    session.commit()

    arm = get_or_generate_arm(request.merchant_id, session, force_refresh=True)
    return {
        "success": not errors,
        "merchant_id": request.merchant_id,
        "products_imported": imported,
        "errors": errors,
        "arm_generated": arm is not None,
    }


@router.get("/mine", summary="Merchants you belong to, with policies (all of them for platform admins)")
def list_my_merchants(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    if user.role == UserRole.PLATFORM_ADMIN:
        rows = [(m, MerchantUserRole.ADMIN) for m in session.exec(select(Merchant).order_by(Merchant.name)).all()]
    else:
        rows = list(session.exec(
            select(Merchant, MerchantUser.role)
            .where(MerchantUser.merchant_id == Merchant.merchant_id, MerchantUser.user_id == user.user_id)
            .order_by(Merchant.name)
        ).all())
    counts = _product_counts(session, [m.merchant_id for m, _ in rows])
    return {"merchants": [
        {**_merchant_out(m), "role": role, "product_count": counts.get(m.merchant_id, 0),
         "created_at": iso_utc(m.created_at)}
        for m, role in rows
    ]}


def _product_counts(session: Session, merchant_ids: list[str]) -> dict[str, int]:
    return dict(session.exec(
        select(Product.merchant_id, func.count()).where(Product.merchant_id.in_(merchant_ids))
        .group_by(Product.merchant_id)
    ).all())


@router.get("/", summary="List all merchants")
def list_merchants(
    session: Session = Depends(get_session),
    category: str | None = Query(default=None, description="Filter by merchant category"),
    active_only: bool = Query(default=True, description="Only show active merchants"),
    limit: int = Query(default=20, ge=1, le=100, description="Max results"),
    offset: int = Query(default=0, ge=0, le=MAX_NUMBER, description="Pagination offset"),
):
    """Public catalog. Spending policies are left out of the list (Phase 10)."""
    query = select(Merchant).where(shown_to())
    if active_only:
        query = query.where(Merchant.is_active.is_(True))
    if category:
        query = query.where(func.lower(Merchant.category) == category.lower())
    total = session.exec(select(func.count()).select_from(query.subquery())).one()
    merchants = session.exec(query.order_by(Merchant.id).offset(offset).limit(limit)).all()
    counts = _product_counts(session, [m.merchant_id for m in merchants])
    return {
        "merchants": [
            {
                "merchant_id": m.merchant_id,
                "name": m.name,
                "currency": m.currency,
                "description": m.description,
                "category": m.category,
                "is_active": m.is_active,
                "product_count": counts.get(m.merchant_id, 0),
            }
            for m in merchants
        ],
        "limit": limit,
        "offset": offset,
        "count": len(merchants),
        "total": total,
    }


@router.get("/{merchant_id}/arm", summary="Get ARM manifest for a merchant")
def get_arm(merchant_id: str, session: Session = Depends(get_session)):
    arm = get_or_generate_arm(merchant_id, session)
    if not arm:
        raise APIError(ErrorCode.MERCHANT_NOT_FOUND, "Merchant not found.", 404)
    return arm.model_dump()


@router.get("/{merchant_id}", summary="Get merchant details")
def get_merchant(merchant_id: str, session: Session = Depends(get_session)):
    merchant = _get_merchant(session, merchant_id)
    products = session.exec(select(Product).where(Product.merchant_id == merchant_id).order_by(Product.id)).all()
    options, taxes = options_of(session, merchant_id), tax.product_taxes(session, merchant_id)
    return {**_merchant_out(merchant), "products": [
        _product_out(p, options.get(p.product_id), taxes.get(p.product_id)) for p in products]}


@router.patch("/{merchant_id}", summary="Update store details, or pause and resume sales")
def update_merchant(
    merchant_id: str,
    request: MerchantUpdateRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    merchant = _get_managed_merchant(session, merchant_id, user)
    for name, value in request.model_dump(exclude_none=True).items():
        setattr(merchant, name, value)
    merchant.updated_at = utc_now()
    session.add(merchant)
    session.commit()
    get_or_generate_arm(merchant_id, session, force_refresh=True)
    return _merchant_out(merchant)


@router.put("/{merchant_id}/policy", summary="Update merchant agent policy")
def update_policy(
    merchant_id: str,
    request: PolicyUpdateRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    merchant = _get_managed_merchant(session, merchant_id, user)
    merchant.max_autonomous_spend_inr = request.max_autonomous_spend_inr
    merchant.approval_threshold_inr = request.approval_threshold_inr
    merchant.set_restricted_categories(request.restricted_categories)
    merchant.refund_authority = request.refund_authority
    merchant.updated_at = utc_now()
    session.add(merchant)
    session.commit()
    get_or_generate_arm(merchant_id, session, force_refresh=True)
    return {"success": True, "merchant_id": merchant_id, "policy_updated": True}


@router.put("/{merchant_id}/products/{product_id}", summary="Add or update one product")
def save_product(
    merchant_id: str,
    product_id: str,
    request: ProductInput,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    if request.product_id != product_id:
        raise APIError(ErrorCode.VALIDATION, "product_id does not match the address.", 422)
    merchant = _get_managed_merchant(session, merchant_id, user)
    product = _save_product(session, merchant_id, request, user)
    merchant.updated_at = utc_now()
    session.add(merchant)
    with _one_at_a_time(session):
        session.commit()
    get_or_generate_arm(merchant_id, session, force_refresh=True)
    return _product_out(product, options_of(session, merchant_id).get(product_id), tax.product_taxes(session, merchant_id).get(product_id))


@router.delete("/{merchant_id}/products/{product_id}", summary="Remove a product from the catalog")
def delete_product(
    merchant_id: str,
    product_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Past orders and receipts keep their own copy of the name and price."""
    merchant = _get_managed_merchant(session, merchant_id, user)
    product = _get_product(session, merchant_id, product_id)
    if not product:
        raise APIError(ErrorCode.PRODUCT_NOT_FOUND, "Product not found.", 404)
    session.delete(product)
    forget_option(session, merchant_id, product_id)
    tax.forget_product_tax(session, merchant_id, product_id)
    merchant.updated_at = utc_now()
    session.add(merchant)
    session.commit()
    get_or_generate_arm(merchant_id, session, force_refresh=True)
    return {"success": True, "product_id": product_id}
