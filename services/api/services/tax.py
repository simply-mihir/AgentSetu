"""
GST invoices and credit notes.

Prices include GST, as consumer prices in India do, so the tax is worked out of
the amount paid. Delivery fee and discount are spread over the products by value.
Amounts are in paise here, because the tax on whole rupees is not whole.
"""
import json
import re

from sqlmodel import Session, delete, func, select

from audit.service import audit_service
from database import run_update
from models.delivery import Delivery
from models.refund import Refund
from models.tax import DocumentKind, ProductTax, StoreTax, TaxDocument
from models.transaction import Transaction
from services.lines import lines_of
from utils.states import NAMES, STATES, UNION_TERRITORIES, state_name
from utils.time import iso_utc, to_ist, utc_now

_DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def valid_gstin(gstin: str) -> bool:
    """State code, PAN, a number, Z and a check digit."""
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", gstin) or gstin[:2] not in NAMES:
        return False
    total = 0
    for position, character in enumerate(gstin[:14]):
        product = _DIGITS.index(character) * (1 + position % 2)
        total += product // 36 + product % 36
    return _DIGITS[-total % 36] == gstin[14]


# ── Settings ────────────────────────────────────────────────────────────────

def store_tax(session: Session, merchant_id: str, lock: bool = False) -> StoreTax | None:
    query = select(StoreTax).where(StoreTax.merchant_id == merchant_id)
    return session.exec(query.with_for_update() if lock else query).first()


def product_taxes(session: Session, merchant_id: str) -> dict[str, ProductTax]:
    return {row.product_id: row for row in session.exec(select(ProductTax).where(ProductTax.merchant_id == merchant_id)).all()}


def product_fields(tax: ProductTax | None) -> dict:
    return {"gst_percent": tax.rate_bp / 100 if tax and tax.rate_bp is not None else None, "hsn_code": tax.hsn_code if tax else ""}


def save_product_tax(session: Session, merchant_id: str, product_id: str, changes: dict) -> None:
    """`changes` may hold gst_percent and hsn_code. The caller commits."""
    row = session.exec(select(ProductTax).where(ProductTax.merchant_id == merchant_id, ProductTax.product_id == product_id)).first()
    if not row and changes.get("gst_percent") is None and not changes.get("hsn_code"):
        return
    row = row or ProductTax(merchant_id=merchant_id, product_id=product_id)
    if "gst_percent" in changes:
        row.rate_bp = None if changes["gst_percent"] is None else round(changes["gst_percent"] * 100)
    row.hsn_code = changes.get("hsn_code", row.hsn_code)
    session.add(row)


def forget_product_tax(session: Session, merchant_id: str, product_id: str) -> None:
    run_update(session, delete(ProductTax).where(ProductTax.merchant_id == merchant_id, ProductTax.product_id == product_id))


# ── Amounts ─────────────────────────────────────────────────────────────────

def spread(amount: int, weights: list[int]) -> list[int]:
    """Whole parts in proportion to the weights, which add up to exactly `amount`."""
    total, before, parts = sum(weights), 0, []
    running = 0
    for weight in weights:
        running += weight
        now = amount * running // total
        parts.append(now - before)
        before = now
    return parts


def _with_tax(line: dict, total_paise: int, same_state: bool) -> dict:
    """Split what was paid for one line into its value and the tax inside it."""
    rate = round(line["gst_percent"] * 100)
    # Within a state the tax has two equal halves, each rounded on its own.
    halves = 2 if same_state else 1
    part = round(total_paise * rate / (halves * (10_000 + rate)))
    return {
        **line, "total_paise": total_paise, "taxable_paise": total_paise - halves * part,
        "cgst_paise": part if same_state else 0, "sgst_paise": part if same_state else 0, "igst_paise": 0 if same_state else part,
    }


def _amounts(data: dict, totals: list[int]) -> dict:
    """Fill in all amounts, given what each line cost and where it goes."""
    supplier, place = data["supplier"]["state_code"], data["place_code"]
    lines = [_with_tax(line, total, supplier == place) for line, total in zip(data["lines"], totals, strict=True)]
    sums = {key: sum(line[key] for line in lines) for key in ("taxable_paise", "cgst_paise", "sgst_paise", "igst_paise", "total_paise")}
    return {**data, "lines": lines, "totals": sums,
            "state_tax": "UTGST" if supplier == place and supplier in UNION_TERRITORIES else "SGST"}


def _recipient(delivery: Delivery | None) -> dict:
    if not delivery:
        return {"name": "", "address": "", "state": ""}
    parts = [delivery.line1, delivery.line2, f"{delivery.city} {delivery.postal_code}".strip()]
    return {"name": delivery.recipient_name, "address": ", ".join(p for p in parts if p), "state": delivery.state}


def _place_code(recipient: dict, supplier_code: str) -> str:
    # Without a delivery address, the place of supply is where the store is.
    return STATES.get(state_name(recipient["state"]) or "", supplier_code)


# ── Documents ───────────────────────────────────────────────────────────────

def _issue(session: Session, store: StoreTax, txn: Transaction, kind: str, data: dict) -> None:
    """The next number of this store. The caller holds the lock on `store` and commits."""
    today = to_ist(utc_now())
    first = today.year if today.month >= 4 else today.year - 1
    year = f"{first % 100:02}{(first + 1) % 100:02}"
    serial = 1 + session.exec(select(func.coalesce(func.max(TaxDocument.serial), 0)).where(
        TaxDocument.merchant_id == store.merchant_id, TaxDocument.kind == kind, TaxDocument.year == year)).one()
    # At most 16 characters are allowed.
    number = f"{store.invoice_prefix}{'C' if kind == DocumentKind.CREDIT_NOTE else ''}/{year}/{serial:05}"
    session.add(TaxDocument(merchant_id=store.merchant_id, transaction_id=txn.transaction_id, kind=kind, year=year,
                            serial=serial, number=number, data_json=json.dumps(data)))
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id, actor="agentsetu",
        event_type=f"tax.{kind}_issued", result=number, flush_only=True,
    )


def _find(session: Session, transaction_id: str, kind: str) -> TaxDocument | None:
    return session.exec(select(TaxDocument).where(TaxDocument.transaction_id == transaction_id, TaxDocument.kind == kind)).first()


def issue_invoice(session: Session, txn: Transaction) -> None:
    """When an order is paid, if its store is registered for GST. The caller has locked the order and commits."""
    store = store_tax(session, txn.merchant_id or "", lock=True)
    if not store or not txn.amount_inr or _find(session, txn.transaction_id, DocumentKind.INVOICE):
        return
    taxes = product_taxes(session, store.merchant_id)
    lines, prices = [], []
    for line in lines_of(session, txn):
        tax = taxes.get(line.product_id)
        rate = tax.rate_bp if tax and tax.rate_bp is not None else store.default_rate_bp
        lines.append({"name": line.name, "quantity": line.quantity, "hsn_code": tax.hsn_code if tax else "", "gst_percent": rate / 100})
        prices.append(line.unit_price_inr * line.quantity)
    recipient = _recipient(session.exec(select(Delivery).where(Delivery.transaction_id == txn.transaction_id)).first())
    data = {
        "supplier": {"name": store.legal_name, "address": store.address, "gstin": store.gstin, "state_code": store.gstin[:2]},
        "recipient": recipient, "place_code": _place_code(recipient, store.gstin[:2]), "lines": lines,
    }
    _issue(session, store, txn, DocumentKind.INVOICE, _amounts(data, spread(txn.amount_inr * 100, prices)))


def issue_credit_note(session: Session, txn: Transaction, refund: Refund) -> None:
    """When money for an invoiced order was paid back. The caller has locked the order and commits."""
    invoice = _find(session, txn.transaction_id, DocumentKind.INVOICE)
    if not invoice:
        return
    printed = json.loads(invoice.data_json)
    amounts = spread(refund.amount_inr * 100, [line["total_paise"] for line in printed["lines"]])
    data = {**_amounts(printed, amounts), "original": {"number": invoice.number, "issued_at": iso_utc(invoice.issued_at)}}
    if note := _find(session, txn.transaction_id, DocumentKind.CREDIT_NOTE):
        note.data_json, note.cancelled = json.dumps(data), False
        session.add(note)
        return
    # The store may have left GST since. Its earlier invoices still need their credit notes.
    store = store_tax(session, invoice.merchant_id, lock=True) or StoreTax(
        merchant_id=invoice.merchant_id, invoice_prefix=invoice.number.split("/")[0], gstin="", legal_name="", address="", default_rate_bp=0)
    _issue(session, store, txn, DocumentKind.CREDIT_NOTE, data)


def cancel_credit_note(session: Session, transaction_id: str) -> None:
    """The refund failed after all."""
    if note := _find(session, transaction_id, DocumentKind.CREDIT_NOTE):
        note.cancelled = True
        session.add(note)


def change_recipient(session: Session, delivery: Delivery) -> None:
    """The buyer corrected the address before anything was sent. Another state changes the kind of tax."""
    for document in session.exec(select(TaxDocument).where(TaxDocument.transaction_id == delivery.transaction_id)).all():
        data = json.loads(document.data_json)
        data["recipient"] = _recipient(delivery)
        data["place_code"] = _place_code(data["recipient"], data["supplier"]["state_code"])
        document.data_json = json.dumps(_amounts(data, [line["total_paise"] for line in data["lines"]]))
        session.add(document)


def forget_recipients(session: Session, own_orders, name: str) -> None:
    """For a deleted account. The state stays, because it decides the tax."""
    for document in session.exec(select(TaxDocument).where(TaxDocument.transaction_id.in_(own_orders))).all():
        data = json.loads(document.data_json)
        data["recipient"] = {"name": name, "address": "", "state": NAMES.get(data["place_code"], "")}
        document.data_json = json.dumps(data)
        session.add(document)


# ── Reading them ────────────────────────────────────────────────────────────

def document_dict(document: TaxDocument) -> dict:
    data = json.loads(document.data_json)
    tax = data["totals"]["total_paise"] - data["totals"]["taxable_paise"]
    title = "Credit note" if document.kind == DocumentKind.CREDIT_NOTE else "Tax invoice" if tax else "Bill of supply"
    return {
        "kind": document.kind, "title": title, "number": document.number, "issued_at": iso_utc(document.issued_at),
        "cancelled": document.cancelled, "place_of_supply": f"{NAMES[data['place_code']]} ({data['place_code']})", **data,
    }


def documents_of(session: Session, transaction_id: str) -> list[dict]:
    rows = session.exec(select(TaxDocument).where(TaxDocument.transaction_id == transaction_id).order_by(TaxDocument.id)).all()
    return [document_dict(row) for row in rows]


def invoice_numbers(session: Session, transaction_ids: list[str]) -> dict[str, str]:
    return dict(session.exec(select(TaxDocument.transaction_id, TaxDocument.number).where(
        TaxDocument.transaction_id.in_(transaction_ids), TaxDocument.kind == DocumentKind.INVOICE)).all())
