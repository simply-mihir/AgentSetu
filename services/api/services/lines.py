"""The products of an order. Orders from before `order_lines` existed have exactly one."""
import json

from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, delete, select

from database import run_update
from models.order_line import OrderLine
from models.transaction import Transaction

MAX_LINES = 20
MAX_QUANTITY = 100


class OrderItem(BaseModel):
    product_id: str = Field(max_length=64)
    quantity: int = Field(default=1, ge=1, le=MAX_QUANTITY)


class OrderRequest(BaseModel):
    merchant_id: str
    discount_code: str | None = Field(default=None, max_length=40)
    items: list[OrderItem] = Field(min_length=1, max_length=MAX_LINES)

    @field_validator("items")
    @classmethod
    def _once_each(cls, value: list[OrderItem]) -> list[OrderItem]:
        if len({item.product_id for item in value}) < len(value):
            raise ValueError("List each product once, with its quantity")
        return value


def quantity_of(txn: Transaction) -> int:
    """For lists, next to the name. An order for several products counts as one."""
    try:
        return json.loads(txn.parsed_constraints).get("selected_quantity") or 1
    except ValueError:
        return 1


def _only_line(txn: Transaction) -> list[OrderLine]:
    if not txn.product_id:
        return []
    quantity = quantity_of(txn)
    return [OrderLine(transaction_id=txn.transaction_id, product_id=txn.product_id, name=txn.product_name or "",
                      quantity=quantity, unit_price_inr=(txn.amount_inr or 0) // quantity)]


def lines_for(session: Session, txns: list[Transaction]) -> dict[str, list[OrderLine]]:
    """By transaction ID, in the order they were chosen."""
    found: dict[str, list[OrderLine]] = {t.transaction_id: [] for t in txns}
    for line in session.exec(
        select(OrderLine).where(OrderLine.transaction_id.in_(list(found))).order_by(OrderLine.id)
    ).all():
        found[line.transaction_id].append(line)
    return {t.transaction_id: found[t.transaction_id] or _only_line(t) for t in txns}


def lines_of(session: Session, txn: Transaction) -> list[OrderLine]:
    return lines_for(session, [txn])[txn.transaction_id]


def replace_lines(session: Session, txn: Transaction, lines: list[OrderLine]) -> None:
    """The caller commits."""
    run_update(session, delete(OrderLine).where(OrderLine.transaction_id == txn.transaction_id))
    session.add_all(lines)


def order_key(lines: list[OrderLine]) -> str:
    """Names the exact contents, so an approval cannot be used for others."""
    if len(lines) == 1:
        return lines[0].product_id
    return "+".join(f"{line.product_id}x{line.quantity}" for line in sorted(lines, key=lambda line: line.product_id))


def summary(lines: list[OrderLine]) -> str:
    """'Honey and 2 more'"""
    return lines[0].name if len(lines) == 1 else f"{lines[0].name} and {len(lines) - 1} more"


def written(lines: list[OrderLine]) -> list[str]:
    return [f"{line.quantity} × {line.name}" for line in lines]


def line_dicts(lines: list[OrderLine]) -> list[dict]:
    return [line.model_dump(include={"product_id", "name", "quantity", "unit_price_inr"}) for line in lines]
