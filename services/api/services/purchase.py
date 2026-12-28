"""
The purchase lifecycle: intent → select → policy → approve → payment link.

REST routes and MCP tools both call these functions, so an agent and a person
always pass through the same checks. After a link exists, services/settlement.py
takes over.
"""
import hashlib
import json
import logging
import uuid

from sqlmodel import Session, func, or_, select

from ai.orchestrator import buyer_orchestrator
from audit.service import audit_service
from capability.service import capability_service
from errors import APIError, ErrorCode
from models.agent_key import AgentKey, AgentOrder
from models.audit import AuditEvent
from models.merchant import Merchant, Product
from models.transaction import Transaction, TransactionState
from models.user import BuyerProfile, User
from payments.razorpay_adapter import razorpay_adapter
from policy.engine import BuyerPolicyContext, PolicyDecision, PolicyEngine, PolicyResult
from services import agent_keys
from services.access import load_transaction
from services.catalog import match_intent
from services.delivery import require_address
from services.options import find_option, label, one_per_group
from utils.time import iso_utc, start_of_day_utc, utc_now

logger = logging.getLogger(__name__)
policy_engine = PolicyEngine()

S = TransactionState
UNPAID_STATES = (S.DRAFT, S.PENDING_APPROVAL, S.APPROVED)
# Money that is spent, or could still be spent through a live link.
COMMITTED_STATES = (S.PAYMENT_LINK_CREATED, S.PAYMENT_UNKNOWN, S.PAYMENT_SUCCESS, S.RECEIPT_ISSUED)


# ── Helpers ─────────────────────────────────────────────────────────────────

def load_json(text: str | None, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def quantity_of(txn: Transaction) -> int:
    """Quantity lives in the constraints JSON, so no column had to be added."""
    return load_json(txn.parsed_constraints, {}).get("selected_quantity") or 1


def make_fingerprint(merchant_id: str, product_id: str, amount: int, approval_id: str) -> str:
    return hashlib.sha256(f"{merchant_id}:{product_id}:{amount}:{approval_id}".encode()).hexdigest()


def find_product(session: Session, merchant_id: str, product_id: str) -> tuple[Merchant, Product]:
    merchant = session.exec(select(Merchant).where(Merchant.merchant_id == merchant_id)).first()
    if not merchant:
        raise APIError(ErrorCode.MERCHANT_NOT_FOUND, "Merchant not found.", 404)
    product = session.exec(
        select(Product).where(Product.product_id == product_id, Product.merchant_id == merchant_id)
    ).first()
    if not product:
        raise APIError(ErrorCode.PRODUCT_NOT_FOUND, "Product not found.", 404)
    return merchant, product


def get_buyer_profile(session: Session, user_id: str, lock: bool = False) -> BuyerProfile:
    """The buyer's limits. Accounts without a profile get the defaults, not unlimited spending."""
    query = select(BuyerProfile).where(BuyerProfile.user_id == user_id)
    if lock:
        query = query.with_for_update()
    return session.exec(query).first() or BuyerProfile(user_id=user_id)


def spent_today(session: Session, user_id: str, exclude: str | None = None, agent: AgentKey | None = None) -> int:
    """With `agent`, only what that key ordered."""
    today = start_of_day_utc()
    # An order can be started on one day and paid on another. What counts is when its link was made.
    link_made_today = select(AuditEvent.transaction_id).where(
        AuditEvent.event_type == "payment.created", AuditEvent.decision == "SUCCESS", AuditEvent.timestamp >= today,
    )
    query = select(func.coalesce(func.sum(Transaction.amount_inr), 0)).where(
        Transaction.buyer_id == user_id,
        or_(Transaction.created_at >= today, Transaction.transaction_id.in_(link_made_today)),
        Transaction.state.in_(COMMITTED_STATES),
    )
    if exclude:
        query = query.where(Transaction.transaction_id != exclude)
    if agent:
        query = query.where(Transaction.transaction_id.in_(agent_keys.own_orders(agent)))
    return int(session.exec(query).one())


def buyer_context(
    session: Session, user_id: str, exclude: str | None = None, lock: bool = False, agent: AgentKey | None = None,
) -> BuyerPolicyContext:
    # The lock stops two simultaneous purchases from both fitting under the daily limit.
    profile = get_buyer_profile(session, user_id, lock=lock)
    context = BuyerPolicyContext(
        per_transaction_auto_limit_inr=profile.per_transaction_auto_limit_inr,
        approval_threshold_inr=profile.approval_threshold_inr,
        daily_limit_inr=profile.daily_limit_inr,
        daily_spent_inr=spent_today(session, user_id, exclude),
        blocked_merchants=load_json(profile.blocked_merchants, []),
        blocked_categories=load_json(profile.blocked_categories, []),
    )
    if agent:
        context.per_transaction_auto_limit_inr = min(profile.per_transaction_auto_limit_inr, agent.max_order_inr)
        context.approval_threshold_inr = min(profile.approval_threshold_inr, agent.max_order_inr)
        spent = spent_today(session, user_id, exclude, agent)
        if agent.daily_limit_inr - spent < profile.daily_limit_inr - context.daily_spent_inr:
            context.daily_limit_inr, context.daily_spent_inr = agent.daily_limit_inr, spent
            context.daily_limit_owner = "this agent key's"
    return context


def policy_dict(result: PolicyResult) -> dict:
    return {
        "decision": result.decision,
        "reason_codes": result.reason_codes,
        "effective_limit_inr": result.effective_limit_inr,
        "message": result.message,
        "requires_approval_above": result.requires_approval_above,
        "can_proceed": result.decision == PolicyDecision.ALLOW,
        "needs_approval": result.decision == PolicyDecision.NEEDS_APPROVAL,
        "is_denied": result.decision == PolicyDecision.DENY,
    }


def _clear_approval(session: Session, txn: Transaction, reason: str) -> None:
    """An approval covers one exact product and amount; any change voids it."""
    txn.approval_id = txn.approved_at = txn.fingerprint = None
    txn.approved_by = None
    capability_service.revoke_for_transaction(session, txn.transaction_id, reason=reason, commit=False)


def _require_state(txn: Transaction, allowed: tuple, action: str) -> None:
    if txn.state not in allowed:
        raise APIError(
            ErrorCode.INVALID_STATE,
            f"Cannot {action}: this order is {S(txn.state).value.replace('_', ' ').lower()}.",
            400,
            {"state": S(txn.state).value},
        )


# ── Steps ───────────────────────────────────────────────────────────────────

def start_intent(
    session: Session, user: User, message: str, channel: str = "web", agent: AgentKey | None = None,
) -> dict:
    """Parse the request, find and rank products, and open a transaction."""
    message = message.strip()
    if not message:
        raise APIError(ErrorCode.VALIDATION, "Tell me what you want to buy.", 422)

    # LLM calls happen before any write, so no lock is held while waiting for them.
    constraints = buyer_orchestrator.parse_intent(message)
    ranked = buyer_orchestrator.score_candidates(match_intent(session, constraints), constraints)
    ranked, total_found = one_per_group(session, ranked, limit=5)
    top = ranked[:3]
    explanation = buyer_orchestrator.generate_comparison(top, constraints, top[0]) if top else ""

    txn = Transaction(
        buyer_id=user.user_id,
        buyer_intent=message,
        parsed_constraints=json.dumps(constraints),
        candidates_json=json.dumps(ranked),
    )
    session.add(txn)
    session.flush()
    if agent:
        session.add(AgentOrder(transaction_id=txn.transaction_id, key_id=agent.key_id))

    def record(**kwargs):
        audit_service.record(
            session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id,
            flush_only=True, **kwargs,
        )

    record(actor=user.user_id, event_type="intent.received", result="parsed", next_state="DRAFT",
           input_summary={"message": message, "channel": channel, **({"agent_key": agent.key_id} if agent else {})})
    record(actor="agentsetu", event_type="catalog.discovered", result=f"{total_found} products matched",
           input_summary={"constraints": constraints, "candidates_found": total_found})
    if top:
        record(actor="agentsetu", event_type="recommendation.made", result="recommendation_generated",
               input_summary={"selected": top[0]["name"], "merchant": top[0]["merchant_name"]})
    session.commit()

    return {
        "transaction_id": txn.transaction_id,
        "correlation_id": txn.correlation_id,
        "state": txn.state,
        "constraints": constraints,
        "candidates": top,
        "total_found": total_found,
        "explanation": explanation,
        "no_results": not ranked,
        "relaxation_hint": None if ranked else _relaxation_hint(session, constraints),
    }


def _relaxation_hint(session: Session, constraints: dict) -> str:
    """Suggest a change only if it would actually produce a result."""
    quantity = constraints.get("quantity") or 1
    budget, days = constraints.get("max_budget_inr"), constraints.get("delivery_sla_days")
    if budget:
        found = match_intent(session, {**constraints, "max_budget_inr": None})
        if found:
            cheapest = min(c["price_inr"] for c in found) * quantity
            return f"Nothing matches within ₹{budget}. The closest match costs ₹{cheapest}."
    if days:
        found = match_intent(session, {**constraints, "delivery_sla_days": None})
        if found:
            fastest = min(c["delivery_sla_days_max"] for c in found)
            return f"Nothing arrives within {days} day{'s' if days != 1 else ''}. The fastest match takes {fastest} days."
    if quantity > 1 and match_intent(session, {**constraints, "quantity": 1}):
        return f"No merchant has {quantity} in stock within your limits. Try a smaller quantity."
    return "No merchant sells that yet. Try different words, or browse a category such as grocery or electronics."


def select_product(
    session: Session, user: User, transaction_id: str, merchant_id: str, product_id: str,
    quantity: int | None = None, agent: AgentKey | None = None,
) -> dict:
    """Choose a product. Can be repeated until a payment link exists."""
    txn = load_transaction(session, user, transaction_id, buyer_action=True, lock=True)
    _require_state(txn, UNPAID_STATES, "change the product")
    merchant, product = find_product(session, merchant_id, product_id)

    name = label(product.name, find_option(session, merchant_id, product_id))

    constraints = load_json(txn.parsed_constraints, {})
    quantity = quantity or constraints.get("quantity") or 1
    constraints["selected_quantity"] = quantity

    _clear_approval(session, txn, reason="selection_changed")
    txn.parsed_constraints = json.dumps(constraints)
    txn.product_id, txn.product_name = product.product_id, name
    txn.merchant_id, txn.merchant_name = merchant.merchant_id, merchant.name
    txn.amount_inr = product.price_inr * quantity
    txn.state = S.PENDING_APPROVAL
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id,
        actor=user.user_id, event_type="product.selected", next_state="PENDING_APPROVAL",
        input_summary={"product": name, "quantity": quantity, "amount_inr": txn.amount_inr},
        result="selected", flush_only=True,
    )
    # A preview, so the buyer learns about a block before trying to pay.
    policy = policy_engine.evaluate(
        merchant, product, txn.amount_inr, quantity=quantity,
        buyer_context=buyer_context(session, txn.buyer_id or user.user_id, exclude=txn.transaction_id, agent=agent),
    )
    session.add(txn)
    session.commit()
    return {
        "transaction_id": txn.transaction_id,
        "state": txn.state,
        "amount_inr": txn.amount_inr,
        "selected": {
            "product_id": product.product_id,
            "name": name,
            "merchant_id": merchant.merchant_id,
            "merchant_name": merchant.name,
            "price_inr": product.price_inr,
            "quantity": quantity,
            "delivery_sla_days": [product.delivery_sla_days_min, product.delivery_sla_days_max],
        },
        "policy": policy_dict(policy),
    }


def preview_policy(
    session: Session, user: User, merchant_id: str, product_id: str, amount_inr: int,
    quantity: int = 1, is_approved: bool = False, agent: AgentKey | None = None,
) -> dict:
    merchant, product = find_product(session, merchant_id, product_id)
    return policy_dict(policy_engine.evaluate(
        merchant, product, amount_inr, is_approved=is_approved, quantity=quantity,
        buyer_context=buyer_context(session, user.user_id, agent=agent),
    ))


def approve(
    session: Session, user: User, transaction_id: str, channel: str = "web", agent: AgentKey | None = None,
) -> dict:
    """Record the buyer's consent to one exact product and amount."""
    if agent and not agent.can_approve:
        raise APIError(
            ErrorCode.BUYER_APPROVAL_REQUIRED,
            "This agent key cannot approve orders. Ask the buyer to approve it on the Orders page in AgentSetu, "
            "then create the payment link.", 403,
        )
    txn = load_transaction(session, user, transaction_id, buyer_action=True, lock=True)
    _require_state(txn, (S.DRAFT, S.PENDING_APPROVAL), "approve")
    if not (txn.merchant_id and txn.product_id and txn.amount_inr):
        raise APIError(ErrorCode.VALIDATION, "Choose a product before approving.", 400)

    txn.approval_id = f"appr_{uuid.uuid4().hex[:8]}"
    txn.approved_by = user.user_id  # always the authenticated user, never request data
    txn.approved_at = utc_now()
    txn.fingerprint = make_fingerprint(txn.merchant_id, txn.product_id, txn.amount_inr, txn.approval_id)
    txn.state = S.APPROVED
    session.add(txn)
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id,
        actor=user.user_id, event_type="approval.granted", decision="APPROVED", next_state="APPROVED",
        input_summary={"amount_inr": txn.amount_inr, "merchant": txn.merchant_name,
                       "product": txn.product_name, "channel": channel},
        result="buyer_consent_recorded", flush_only=True,
    )
    session.commit()
    return {
        "transaction_id": txn.transaction_id,
        "approval_id": txn.approval_id,
        "approved_by": txn.approved_by,
        "state": txn.state,
        "approved_at": iso_utc(txn.approved_at),
        "fingerprint": txn.fingerprint,
    }


def create_payment_link(session: Session, user: User, transaction_id: str, agent: AgentKey | None = None) -> dict:
    """
    The payment gate. In one locked database transaction:
    price and stock re-check → policy → one-time capability → Razorpay.
    """
    txn = load_transaction(session, user, transaction_id, buyer_action=True, lock=True)

    if txn.razorpay_payment_link_id and txn.state in COMMITTED_STATES:
        return {
            "transaction_id": txn.transaction_id,
            "payment_link_id": txn.razorpay_payment_link_id,
            "payment_link_url": txn.razorpay_payment_link_url,
            "amount_inr": txn.amount_inr,
            "state": txn.state,
            "needs_approval": False,
            "idempotent": True,
        }
    _require_state(txn, UNPAID_STATES, "create a payment link")
    if not (txn.merchant_id and txn.product_id and txn.amount_inr):
        raise APIError(ErrorCode.VALIDATION, "Choose a product before paying.", 400)

    merchant, product = find_product(session, txn.merchant_id, txn.product_id)
    quantity = quantity_of(txn)
    buyer_id = txn.buyer_id or user.user_id

    def record(**kwargs):
        audit_service.record(
            session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id,
            flush_only=True, **kwargs,
        )

    current_amount = product.price_inr * quantity
    if current_amount != txn.amount_inr:
        original = txn.amount_inr
        _clear_approval(session, txn, reason="price_changed")
        txn.amount_inr = current_amount
        txn.state = S.PENDING_APPROVAL
        session.add(txn)
        record(actor="agentsetu", event_type="price.changed", next_state="PENDING_APPROVAL",
               input_summary={"original_price_inr": original, "new_price_inr": current_amount},
               result="approval_reset")
        session.commit()
        raise APIError(
            ErrorCode.PRICE_CHANGED,
            f"The price changed from ₹{original} to ₹{current_amount}. Please review it before paying.",
            409, {"new_price_inr": current_amount, "original_price_inr": original},
        )

    if not product.availability or product.inventory_count < quantity:
        raise APIError(
            ErrorCode.INVENTORY_CHANGED,
            f"Only {product.inventory_count} left in stock." if product.availability and product.inventory_count > 0
            else "This product is no longer available.",
            409, {"inventory_count": product.inventory_count if product.availability else 0},
        )

    # An approval counts only for the exact product and amount that was approved.
    is_approved = txn.state == S.APPROVED and bool(txn.approval_id) and txn.fingerprint == make_fingerprint(
        txn.merchant_id, txn.product_id, txn.amount_inr, txn.approval_id or "",
    )
    policy = policy_engine.evaluate(
        merchant, product, txn.amount_inr, is_approved=is_approved, quantity=quantity,
        buyer_context=buyer_context(session, buyer_id, exclude=txn.transaction_id, lock=True, agent=agent),
    )
    next_state = {
        PolicyDecision.ALLOW: S.PAYMENT_LINK_CREATED,
        PolicyDecision.NEEDS_APPROVAL: S.PENDING_APPROVAL,
        PolicyDecision.DENY: S.CANCELLED,
    }[policy.decision]
    txn.policy_result = policy.decision.value
    txn.policy_reason_codes = json.dumps(policy.reason_codes)
    session.add(txn)
    record(actor="agentsetu", event_type="policy.decision", decision=policy.decision.value,
           reason_codes=policy.reason_codes, policy_result=policy.decision.value, next_state=next_state.value,
           input_summary={"amount_inr": txn.amount_inr, "quantity": quantity, "is_approved": is_approved})

    if policy.decision == PolicyDecision.DENY:
        txn.state, txn.failure_reason = S.CANCELLED, policy.message
        session.commit()
        raise APIError(
            ErrorCode.POLICY_BLOCKED, policy.message, 403,
            {"reason_codes": policy.reason_codes, "effective_limit_inr": policy.effective_limit_inr},
        )

    if policy.decision == PolicyDecision.NEEDS_APPROVAL:
        txn.state = S.PENDING_APPROVAL
        session.commit()
        return {
            "transaction_id": txn.transaction_id,
            "state": txn.state,
            "needs_approval": True,
            "message": policy.message,
            "amount_inr": txn.amount_inr,
            "requires_approval_above": policy.requires_approval_above,
            "reason_codes": policy.reason_codes,
        }

    require_address(session, txn, buyer_id)

    binding = {"transaction_id": txn.transaction_id, "merchant_id": merchant.merchant_id,
               "amount_inr": txn.amount_inr, "buyer_id": buyer_id}
    cap = capability_service.issue_capability(
        session, product_id=product.product_id, approval_id=txn.approval_id, commit=False, **binding,
    )
    ok, reason = capability_service.consume_capability(session, capability_id=cap.capability_id, **binding)
    if not ok:
        raise APIError(reason, "This payment could not be authorized. Please try again.", 400)

    product_name = txn.product_name or product.name
    link = razorpay_adapter.create_payment_link(
        amount_inr=txn.amount_inr,
        merchant_name=merchant.name,
        product_name=product_name if quantity == 1 else f"{quantity} × {product_name}",
        transaction_id=txn.transaction_id,
        # Razorpay rejects a repeated reference, so every attempt needs its own.
        reference_id=f"{txn.transaction_id}-{cap.capability_id[-6:]}",
    )
    if not link.success:
        # Nothing was charged and no link was shown, so the order stays payable.
        record(actor="razorpay", event_type="payment.created", decision="FAILED",
               error_code="RAZORPAY_API_ERROR", result=link.error)
        session.commit()
        raise APIError(
            ErrorCode.PAYMENT_FAILED,
            "The payment provider could not create a link. Nothing was charged. Please try again.",
            502,
        )

    txn.razorpay_payment_link_id = link.payment_link_id
    txn.razorpay_payment_link_url = link.payment_link_url
    txn.state = S.PAYMENT_LINK_CREATED
    record(actor="agentsetu", event_type="payment.created", decision="SUCCESS",
           payment_reference=link.payment_link_id, next_state="PAYMENT_LINK_CREATED",
           input_summary={"amount_inr": txn.amount_inr, "capability_id": cap.capability_id},
           result="payment_link_created")
    session.commit()
    return {
        "transaction_id": txn.transaction_id,
        "payment_link_id": txn.razorpay_payment_link_id,
        "payment_link_url": txn.razorpay_payment_link_url,
        "amount_inr": txn.amount_inr,
        "state": txn.state,
        "policy_decision": policy.decision,
        "needs_approval": False,
        "capability_id": cap.capability_id,
    }


def buy_again(session: Session, user: User, transaction_id: str) -> dict:
    """Start a fresh order for the same item, after a finished, failed or cancelled one."""
    old = load_transaction(session, user, transaction_id, buyer_action=True)
    _require_state(old, (S.RECEIPT_ISSUED, S.RECOVERY_PROPOSED, S.CANCELLED, S.PAYMENT_FAILED), "order again")
    if not (old.merchant_id and old.product_id):
        raise APIError(ErrorCode.VALIDATION, "No product was chosen in that order.", 400)
    find_product(session, old.merchant_id, old.product_id)
    txn = Transaction(
        buyer_id=user.user_id,
        buyer_intent=old.buyer_intent,
        parsed_constraints=old.parsed_constraints,
        candidates_json=old.candidates_json,
    )
    session.add(txn)
    session.flush()
    audit_service.record(
        session, transaction_id=txn.transaction_id, correlation_id=txn.correlation_id,
        actor=user.user_id, event_type="order.repeated", next_state="DRAFT",
        input_summary={"previous_transaction_id": old.transaction_id}, result="created", flush_only=True,
    )
    return select_product(session, user, txn.transaction_id, old.merchant_id, old.product_id, quantity_of(old))


# ── Serializers ─────────────────────────────────────────────────────────────

def transaction_summary(t: Transaction) -> dict:
    intent = t.buyer_intent or ""
    return {
        "transaction_id": t.transaction_id,
        "correlation_id": t.correlation_id,
        "state": t.state,
        "buyer_intent": intent[:80] + "..." if len(intent) > 80 else intent,
        "merchant_id": t.merchant_id,
        "merchant_name": t.merchant_name,
        "product_name": t.product_name,
        "quantity": quantity_of(t),
        "amount_inr": t.amount_inr,
        "created_at": iso_utc(t.created_at),
    }


def transaction_detail(t: Transaction) -> dict:
    return {
        **transaction_summary(t),
        "buyer_intent": t.buyer_intent,
        "parsed_constraints": load_json(t.parsed_constraints, {}),
        "candidates": load_json(t.candidates_json, []),
        "product_id": t.product_id,
        "policy_result": t.policy_result,
        "policy_reason_codes": load_json(t.policy_reason_codes, []),
        "approval_id": t.approval_id,
        "approved_at": iso_utc(t.approved_at),
        "razorpay_payment_link_id": t.razorpay_payment_link_id,
        "razorpay_payment_link_url": t.razorpay_payment_link_url,
        "fingerprint": t.fingerprint,
        "failure_reason": t.failure_reason,
        "recovery_action": t.recovery_action,
        "updated_at": iso_utc(t.updated_at),
    }
