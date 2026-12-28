"""GST: who a store is for the tax office, what it charges, and the documents it issued."""
from pydantic import NaiveDatetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class StoreTax(SQLModel, table=True):
    """Only for stores registered for GST. Others issue no invoices."""
    __tablename__ = "store_tax"

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", unique=True)
    gstin: str
    legal_name: str
    address: str
    invoice_prefix: str = "INV"
    default_rate_bp: int  # hundredths of a percent, for products without their own rate


class ProductTax(SQLModel, table=True):
    __tablename__ = "product_tax"
    __table_args__ = (UniqueConstraint("merchant_id", "product_id", name="uq_product_tax"),)

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    product_id: str
    rate_bp: int | None = None
    hsn_code: str = ""


class DocumentKind:
    INVOICE = "invoice"
    CREDIT_NOTE = "credit_note"  # for money that was paid back


class TaxDocument(SQLModel, table=True):
    """Numbers run without gaps per store, kind and financial year, so rows are never deleted."""
    __tablename__ = "tax_documents"
    __table_args__ = (
        UniqueConstraint("merchant_id", "kind", "year", "serial", name="uq_tax_document_serial"),
        UniqueConstraint("transaction_id", "kind", name="uq_tax_document_order"),
    )

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    transaction_id: str = Field(foreign_key="transactions.transaction_id", index=True)
    kind: str
    year: str  # "2627" is April 2026 to March 2027
    serial: int
    number: str
    issued_at: NaiveDatetime = Field(default_factory=utc_now)
    cancelled: bool = False  # a credit note whose refund did not go through after all
    data_json: str  # everything printed on it, as it was on that day
