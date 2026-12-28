"""
MCP tool-call handler.

A thin adapter: each tool validates its arguments and calls the same service
function as the matching REST route, so agents get no shortcut around policy.

SECURITY:
  - Identity comes from the JWT or agent key attached to the MCP request.
  - An agent key reaches only the orders it started, within its own limits.
  - Protected tools reject calls without a valid token.
  - No tool argument can override the caller's identity.
"""
import logging
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError
from sqlmodel import Session, func, or_, select

from arm.generator import get_or_generate_arm
from audit import seals
from errors import APIError
from mcp.tools import PAGE_SIZE, PUBLIC_TOOLS, TOOLS_BY_NAME
from models.agent_key import AgentKey
from models.merchant import Merchant, Product
from models.transaction import Transaction
from models.user import User, UserRole
from services import agent_keys, delivery, purchase, settlement
from services.access import load_transaction, merchant_ids_for
from services.catalog import search_products, shown_to
from services.charges import charge_dict, charges_of
from services.lines import OrderRequest, line_dicts, lines_of

logger = logging.getLogger("agentsetu.mcp")

Args = dict[str, Any]
_JSON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list}
_STATUS = {"UNKNOWN_TOOL": 400, "AUTH_REQUIRED": 401, "NOT_FOUND": 404, "VALIDATION_ERROR": 422}


class MCPError(APIError):
    """Raised when a tool call fails before reaching a service."""
    def __init__(self, message: str, code: str = "TOOL_ERROR"):
        super().__init__(code, message, _STATUS.get(code, 400))


def validate_arguments(tool: dict, arguments: Args) -> Args:
    """Check arguments against the tool's own inputSchema. Unknown ones are dropped."""
    schema = tool["inputSchema"]
    clean: Args = {}
    for name, spec in schema["properties"].items():
        value = arguments.get(name)
        if value is None or value == "":
            if name in schema["required"]:
                raise MCPError(f"{name} is required", code="VALIDATION_ERROR")
            continue
        if spec["type"] == "integer" and isinstance(value, float) and value.is_integer():
            value = int(value)  # JSON has one number type, so 449.0 is a valid integer
        if not isinstance(value, _JSON_TYPES[spec["type"]]) or (isinstance(value, bool) and spec["type"] != "boolean"):
            raise MCPError(f"{name} must be of type {spec['type']}", code="VALIDATION_ERROR")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise MCPError(f"{name} exceeds {spec['maxLength']} characters", code="VALIDATION_ERROR")
        if ("minimum" in spec and value < spec["minimum"]) or ("maximum" in spec and value > spec["maximum"]):
            raise MCPError(f"{name} must be between {spec['minimum']} and {spec['maximum']}", code="VALIDATION_ERROR")
        clean[name] = value
    return clean


def handle_tool_call(
    tool_name: str, arguments: Args, session: Session, user: User | None = None, agent: AgentKey | None = None,
) -> Args:
    """Execute an MCP tool call. Raises APIError on any expected failure."""
    tool = TOOLS_BY_NAME.get(tool_name)
    if tool is None:
        raise MCPError(f"Unknown tool: {tool_name}", code="UNKNOWN_TOOL")
    logger.info("MCP tool_call: %s user=%s", tool_name, user.user_id if user else "anon")
    if tool_name in PUBLIC_TOOLS:
        return _PUBLIC_HANDLERS[tool_name](validate_arguments(tool, arguments), session)
    if user is None:
        raise MCPError("Authentication required. Attach a valid token or agent key to use this tool.", code="AUTH_REQUIRED")
    clean = validate_arguments(tool, arguments)
    reference = clean.get("transaction_id") or clean.get("correlation_id")
    if agent and reference:
        agent_keys.require_own_order(session, agent, reference)
    if tool_name in _LIMITED_HANDLERS:
        return _LIMITED_HANDLERS[tool_name](clean, session, user, agent)
    return _USER_HANDLERS[tool_name](clean, session, user)


# ── Public tools ────────────────────────────────────────────────────────────

def _discover_products(args: Args, session: Session) -> Args:
    limit, offset = args.pop("limit", PAGE_SIZE), args.pop("offset", 0)
    products = search_products(session, **args)
    return {"products": products[offset:offset + limit], "total": len(products)}


def _get_merchant_arm(args: Args, session: Session) -> Args:
    arm = get_or_generate_arm(args["merchant_id"], session)
    if not arm:
        raise MCPError(f"Merchant not found: {args['merchant_id']}", code="NOT_FOUND")
    return arm.model_dump()


def _list_merchants(args: Args, session: Session) -> Args:
    rows = session.exec(
        select(Merchant, func.count(Product.id))
        .outerjoin(Product, Product.merchant_id == Merchant.merchant_id)
        .where(Merchant.is_active.is_(True), shown_to())
        .group_by(Merchant.id)
        .order_by(Merchant.id)
    ).all()
    return {"total": len(rows), "merchants": [{
        "merchant_id": m.merchant_id,
        "name": m.name,
        "category": m.category,
        "description": m.description,
        "currency": m.currency,
        "product_count": count,
        "max_autonomous_spend_inr": m.max_autonomous_spend_inr,
        "approval_threshold_inr": m.approval_threshold_inr,
    } for m, count in rows]}


# ── Tools for signed-in users ───────────────────────────────────────────────

def _list_transactions(args: Args, session: Session, user: User, agent: AgentKey | None) -> Args:
    query = select(Transaction)
    if agent:
        query = query.where(Transaction.transaction_id.in_(agent_keys.own_orders(agent)))
    elif user.role != UserRole.PLATFORM_ADMIN:
        query = query.where(or_(
            Transaction.buyer_id == user.user_id,
            Transaction.merchant_id.in_(merchant_ids_for(session, user)),
        ))
    total = session.exec(select(func.count()).select_from(query.subquery())).one()
    txns = session.exec(
        query.order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .offset(args.get("offset", 0)).limit(args.get("limit", PAGE_SIZE))
    ).all()
    return {"transactions": [purchase.transaction_summary(t) for t in txns], "total": total}


def _get_transaction(args: Args, session: Session, user: User) -> Args:
    txn = load_transaction(session, user, args["transaction_id"])
    return {**purchase.transaction_detail(txn), "items": line_dicts(lines_of(session, txn)),
            "charges": charge_dict(charges_of(session, txn)), "delivery": delivery.delivery_for(session, user, txn)}


def _problems(e: ValidationError) -> MCPError:
    return MCPError("; ".join(
        f"{'.'.join(str(part) for part in err['loc'])}: {err['msg'].removeprefix('Value error, ')}" for err in e.errors()
    ), code="VALIDATION_ERROR")


def _create_order(args: Args, session: Session, user: User, agent: AgentKey | None) -> Args:
    try:
        order = OrderRequest(**args)
    except ValidationError as e:
        raise _problems(e) from None
    return purchase.start_order(session, user, order.merchant_id, [(i.product_id, i.quantity) for i in order.items],
                                channel="mcp", agent=agent, discount_code=order.discount_code)


def _set_delivery_address(args: Args, session: Session, user: User) -> Args:
    transaction_id = args.pop("transaction_id")
    try:
        address = delivery.Address(**args)
    except ValidationError as e:
        raise _problems(e) from None
    return {"transaction_id": transaction_id, "delivery": delivery.set_address(session, user, transaction_id, address)}


def _get_audit_timeline(args: Args, session: Session, user: User) -> Args:
    from routes.audit import find_timeline, serialize_event  # routes import this module
    events = find_timeline(session, user, args["correlation_id"])
    return {
        "correlation_id": args["correlation_id"],
        "events": [serialize_event(e) for e in events],
        "total_events": len(events),
        "integrity": seals.check(session, events[0].transaction_id) if events else None,
    }


_PUBLIC_HANDLERS: dict[str, Callable[[Args, Session], Args]] = {
    "discover_products": _discover_products,
    "get_merchant_arm": _get_merchant_arm,
    "list_merchants": _list_merchants,
}

# These depend on the limits of the agent key, if there is one.
_LIMITED_HANDLERS: dict[str, Callable[[Args, Session, User, AgentKey | None], Args]] = {
    "process_purchase_intent": lambda a, s, u, k: purchase.start_intent(s, u, a["message"], channel="mcp", agent=k),
    "select_product": lambda a, s, u, k: purchase.select_product(s, u, **a, agent=k),
    "create_order": _create_order,
    "evaluate_policy": lambda a, s, u, k: purchase.preview_policy(s, u, **a, agent=k),
    "approve_transaction": lambda a, s, u, k: purchase.approve(s, u, a["transaction_id"], channel="mcp", agent=k),
    "create_payment_link": lambda a, s, u, k: purchase.create_payment_link(s, u, a["transaction_id"], agent=k),
    "list_transactions": _list_transactions,
}

_USER_HANDLERS: dict[str, Callable[[Args, Session, User], Args]] = {
    "verify_payment": lambda a, s, u: settlement.verify_payment(s, u, a["transaction_id"]),
    "get_receipt": lambda a, s, u: settlement.build_receipt(s, u, a["transaction_id"]),
    "cancel_order": lambda a, s, u: settlement.cancel(s, u, a["transaction_id"]),
    "request_refund": lambda a, s, u: settlement.request_refund(
        s, u, a["transaction_id"], a["reason"], a.get("amount_inr")),
    "set_delivery_address": _set_delivery_address,
    "get_transaction": _get_transaction,
    "get_audit_timeline": _get_audit_timeline,
}
