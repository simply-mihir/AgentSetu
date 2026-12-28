"""
Deterministic Policy Engine.
The LLM may propose; this code approves.
All money-movement decisions go through here — no exceptions.

Rules, in order (the first DENY wins):
 1. Product available and enough stock
 2. Merchant active
 3. Category not restricted by the merchant
 4. Merchant not blocked by the buyer
 5. Category not blocked by the buyer
 6. Amount equals the sum of unit price × quantity
 7. Within the buyer's daily limit
 8. Within the approval threshold (the lower of merchant and buyer). Approval
    cannot override this.
 9. Above the auto-spend limit (the lower of merchant and buyer) needs approval
"""
from dataclasses import dataclass, field
from enum import Enum

from models.merchant import Merchant, Product


class PolicyDecision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"


@dataclass
class BuyerPolicyContext:
    """Buyer-side policy data loaded from BuyerProfile (server-side only)."""
    per_transaction_auto_limit_inr: int | None = None
    approval_threshold_inr: int | None = None
    daily_limit_inr: int | None = None
    daily_spent_inr: int = 0  # paid today, plus links that can still be paid
    blocked_merchants: list[str] = field(default_factory=list)
    blocked_categories: list[str] = field(default_factory=list)
    daily_limit_owner: str = "your"  # or "this agent key's"


@dataclass
class PolicyResult:
    decision: PolicyDecision
    reason_codes: list[str] = field(default_factory=list)
    effective_limit_inr: int | None = None
    message: str = ""
    requires_approval_above: int | None = None


class PolicyEngine:
    """
    Deterministic authorization engine.
    Rules are evaluated in order; first DENY wins.
    """

    def evaluate(
        self,
        merchant: Merchant,
        product: Product,
        amount_inr: int,
        buyer_limit_inr: int | None = None,
        is_approved: bool = False,
        buyer_context: BuyerPolicyContext | None = None,
        quantity: int = 1,
    ) -> PolicyResult:
        """One product. The amount must be its price × quantity."""
        return self.evaluate_order(merchant, [(product, quantity)], amount_inr, buyer_limit_inr, is_approved, buyer_context)

    def evaluate_order(
        self,
        merchant: Merchant,
        items: list[tuple[Product, int]],
        amount_inr: int,
        buyer_limit_inr: int | None = None,
        is_approved: bool = False,
        buyer_context: BuyerPolicyContext | None = None,
        extra_inr: int = 0,
    ) -> PolicyResult:
        """
        Every product must pass, and the limits apply to the whole order.
        `extra_inr` is the delivery fee minus any discount, computed by services/charges.py.
        """
        def deny(code: str, message: str, product: Product | None = None) -> PolicyResult:
            if product and len(items) > 1:
                message = f"{product.name}: {message}"
            return PolicyResult(decision=PolicyDecision.DENY, reason_codes=[code], message=message)

        # ── 1. Product availability ──────────────────────────────────────────
        for product, quantity in items:
            if not product.availability:
                return deny("PRODUCT_UNAVAILABLE", "Product is not available.", product)
            if product.inventory_count <= 0:
                return deny("OUT_OF_STOCK", "Product is out of stock.", product)
            if product.inventory_count < quantity:
                return deny("INSUFFICIENT_STOCK", f"Only {product.inventory_count} left in stock.", product)

        # ── 2. Merchant active ───────────────────────────────────────────────
        if not merchant.is_active:
            return deny("MERCHANT_INACTIVE", "Merchant is not currently accepting agent orders.")

        # ── 3. Merchant restricted category ──────────────────────────────────
        restricted = [r.lower() for r in merchant.get_restricted_categories()]
        for product, _ in items:
            if product.category.lower() in restricted:
                return deny("RESTRICTED_CATEGORY", f"Category '{product.category}' is restricted for autonomous purchase.", product)

        # ── 4. Buyer blocked merchant (Phase 3) ─────────────────────────────
        if buyer_context and merchant.merchant_id in buyer_context.blocked_merchants:
            return deny("BUYER_BLOCKED_MERCHANT", f"You have blocked purchases from '{merchant.name}'.")

        # ── 5. Buyer blocked category (Phase 3) ─────────────────────────────
        blocked = [c.lower() for c in buyer_context.blocked_categories] if buyer_context else []
        for product, _ in items:
            if product.category.lower() in blocked:
                return deny("BUYER_BLOCKED_CATEGORY", f"You have blocked purchases in category '{product.category}'.", product)

        # ── 6. Exact amount vs product prices ────────────────────────────────
        expected = sum(product.price_inr * quantity for product, quantity in items) + extra_inr
        if amount_inr != expected:
            return deny("AMOUNT_MISMATCH", f"Requested amount ₹{amount_inr} does not match product price ₹{expected}.")

        # ── 7. Buyer daily limit (Phase 3) ───────────────────────────────────
        if buyer_context and buyer_context.daily_limit_inr is not None:
            projected = buyer_context.daily_spent_inr + amount_inr
            if projected > buyer_context.daily_limit_inr:
                remaining = max(0, buyer_context.daily_limit_inr - buyer_context.daily_spent_inr)
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason_codes=["DAILY_LIMIT_EXCEEDED"],
                    effective_limit_inr=buyer_context.daily_limit_inr,
                    message=(
                        f"This purchase (₹{amount_inr}) would exceed {buyer_context.daily_limit_owner} daily limit "
                        f"of ₹{buyer_context.daily_limit_inr}. "
                        f"Spent today: ₹{buyer_context.daily_spent_inr}. "
                        f"Remaining: ₹{remaining}."
                    ),
                )

        # ── 8. Hard ceiling — approval cannot override it ────────────────────
        buyer_limit = buyer_limit_inr
        threshold = merchant.approval_threshold_inr
        if buyer_context:
            if buyer_context.per_transaction_auto_limit_inr is not None:
                buyer_limit = buyer_context.per_transaction_auto_limit_inr
            if buyer_context.approval_threshold_inr is not None:
                threshold = min(threshold, buyer_context.approval_threshold_inr)
        # A limit of 0 is a real limit ("always ask me"), not a missing one.
        auto_limit = merchant.max_autonomous_spend_inr
        if buyer_limit is not None:
            auto_limit = min(auto_limit, buyer_limit)

        if amount_inr > auto_limit and amount_inr > threshold:
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason_codes=["OVER_LIMIT", "EXCEEDS_APPROVAL_THRESHOLD"],
                effective_limit_inr=threshold,
                message=f"Amount ₹{amount_inr} exceeds approval threshold ₹{threshold}."
            )

        # ── 9. Above the auto limit — needs explicit approval ────────────────
        if amount_inr > auto_limit and not is_approved:
            return PolicyResult(
                decision=PolicyDecision.NEEDS_APPROVAL,
                reason_codes=["NEEDS_APPROVAL", "OVER_AUTO_LIMIT"],
                effective_limit_inr=auto_limit,
                requires_approval_above=auto_limit,
                message=f"Amount ₹{amount_inr} exceeds autonomous limit ₹{auto_limit}. Buyer approval required."
            )

        return PolicyResult(
            decision=PolicyDecision.ALLOW,
            reason_codes=["WITHIN_SPEND_CAP", "CATEGORY_ALLOWED"] + (["BUYER_APPROVED"] if is_approved else []),
            effective_limit_inr=auto_limit,
            message="Transaction authorized."
        )
