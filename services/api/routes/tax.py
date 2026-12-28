"""A store's GST details, and its invoices as a file for the tax return."""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlmodel import Session, select

from arm.schema import GstPercent
from auth.dependencies import assert_merchant_owner_or_admin, get_current_user
from database import get_session
from errors import APIError, ErrorCode
from models.tax import StoreTax, TaxDocument
from models.user import User
from services import tax
from services.purchase import one_at_a_time
from utils.csv import write_csv
from utils.time import IST, to_ist, utc_now

router = APIRouter()


def _gstin(value: str) -> str:
    value = "".join(value.split()).upper()
    if not tax.valid_gstin(value):
        raise ValueError("That is not a valid GSTIN. Check it for typing mistakes")
    return value


class StoreTaxInput(BaseModel):
    gstin: Annotated[str, Field(max_length=30), AfterValidator(_gstin)]
    legal_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    # An invoice number has at most 16 characters.
    invoice_prefix: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9]{1,3}$")] = "INV"
    default_gst_percent: GstPercent


def _out(store: StoreTax | None) -> dict:
    return {"registration": store and {
        "gstin": store.gstin, "legal_name": store.legal_name, "address": store.address,
        "invoice_prefix": store.invoice_prefix, "default_gst_percent": store.default_rate_bp / 100,
    }}


@router.get("/{merchant_id}/tax", summary="GST details of a store")
def get_tax(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    return _out(tax.store_tax(session, merchant_id))


@router.put("/{merchant_id}/tax", summary="Register a store for GST invoices, or change its details")
def save_tax(
    merchant_id: str, body: StoreTaxInput, session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    """Orders paid from now on get an invoice. Earlier invoices keep the details they were issued with."""
    assert_merchant_owner_or_admin(merchant_id, user, session)
    fields = body.model_dump(exclude={"default_gst_percent"}) | {"default_rate_bp": round(body.default_gst_percent * 100)}
    store = tax.store_tax(session, merchant_id, lock=True)
    store = store.sqlmodel_update(fields) if store else StoreTax(merchant_id=merchant_id, **fields)
    session.add(store)
    with one_at_a_time(session):
        session.commit()
    return _out(store)


@router.delete("/{merchant_id}/tax", summary="Stop issuing GST invoices")
def remove_tax(merchant_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    if store := tax.store_tax(session, merchant_id, lock=True):
        session.delete(store)
        session.commit()
    return _out(None)


@router.get("/{merchant_id}/tax/documents.csv", summary="Invoices and credit notes of one month, per tax rate")
def export_documents(
    merchant_id: str, month: Annotated[str, Query(pattern=r"^20\d{2}-(0[1-9]|1[0-2])$", description="YYYY-MM")],
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    assert_merchant_owner_or_admin(merchant_id, user, session)
    start = datetime.fromisoformat(f"{month}-01")
    end = (start + timedelta(days=32)).replace(day=1)
    if start > to_ist(utc_now()).replace(tzinfo=None):
        raise APIError(ErrorCode.VALIDATION, "That month has not started yet.", 400)
    first, last = ((day - (IST.utcoffset(None) or timedelta())) for day in (start, end))
    rows = []
    for document in session.exec(select(TaxDocument).where(
        TaxDocument.merchant_id == merchant_id, TaxDocument.issued_at >= first, TaxDocument.issued_at < last,
    ).order_by(TaxDocument.id)).all():
        printed = tax.document_dict(document)
        sums: dict[tuple, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for line in printed["lines"]:
            for key in ("taxable_paise", "igst_paise", "cgst_paise", "sgst_paise", "total_paise"):
                sums[(line["hsn_code"], line["gst_percent"])][key] += line[key]
        for (hsn, percent), amounts in sums.items():
            rows.append({
                "number": document.number, "date": to_ist(document.issued_at).date().isoformat(), "document": printed["title"],
                "for_invoice": printed.get("original", {}).get("number", ""), "cancelled": "yes" if document.cancelled else "",
                "place_of_supply": printed["place_of_supply"], "hsn_code": hsn, "gst_percent": f"{percent:g}",
                **{key.replace("_paise", "_inr"): f"{value / 100:.2f}" for key, value in amounts.items()},
                "transaction_id": document.transaction_id,
            })
    columns = ["number", "date", "document", "for_invoice", "cancelled", "place_of_supply", "hsn_code", "gst_percent",
               "taxable_inr", "igst_inr", "cgst_inr", "sgst_inr", "total_inr", "transaction_id"]
    return Response(write_csv(columns, rows), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="gst-{month}.csv"'})
