"""
MCP tool definitions for AgentSetu.

Each tool is a dict conforming to the MCP tool schema:
  { name, description, inputSchema: { type, properties, required } }

Tools are grouped by capability:
  - Discovery (public): discover_products, get_merchant_arm, list_merchants
  - Transaction (auth required): process_purchase_intent, select_product, create_order,
    evaluate_policy, approve_transaction, set_delivery_address, cancel_order
  - Payment (auth required): create_payment_link, verify_payment, get_receipt, request_refund
  - Audit (auth required): get_transaction, list_transactions, get_audit_timeline
"""

from typing import Any

from services.lines import MAX_LINES
from utils.numbers import MAX_NUMBER

# ── Tool definitions ────────────────────────────────────────────────────────

PAGE_SIZE = 50
PAGE: dict[str, Any] = {
    "limit": {"type": "integer", "description": f"Most results to return. Defaults to {PAGE_SIZE}",
              "minimum": 1, "maximum": 200},
    "offset": {"type": "integer", "description": "Results to skip, to get the next page",
               "minimum": 0, "maximum": MAX_NUMBER},
}

TOOLS: list[dict[str, Any]] = [
    # ── Discovery (public) ──────────────────────────────────────────────────
    {
        "name": "discover_products",
        "description": (
            "Search the AgentSetu product registry by constraints. "
            "Returns in-stock products of active merchants that match every filter, "
            "50 at a time; `total` counts all matches. "
            "Products with the same `group_id` are sizes or colours of one thing, told apart by `options`. "
            "No authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Product category filter (e.g. 'grocery', 'electronics', 'spices')",
                },
                "max_price": {
                    "type": "integer",
                    "description": "Maximum price in INR",
                },
                "delivery_sla": {
                    "type": "integer",
                    "description": "Maximum delivery days",
                },
                "keyword": {
                    "type": "string",
                    "description": "Keyword search across product names and descriptions",
                },
                "merchant_id": {
                    "type": "string",
                    "description": "Filter to a specific merchant",
                },
                **PAGE,
            },
            "required": [],
        },
    },
    {
        "name": "get_merchant_arm",
        "description": (
            "Retrieve the Agent-Readable Manifest (ARM) for a merchant. "
            "The ARM is a machine-readable JSON document containing products, policies, "
            "and capabilities — but never payment credentials. No authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {
                    "type": "string",
                    "description": "The merchant's unique identifier",
                },
            },
            "required": ["merchant_id"],
        },
    },
    {
        "name": "list_merchants",
        "description": (
            "List all active merchants in the AgentSetu registry. "
            "Returns merchant name, category, product count, and policy summary. "
            "No authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    # ── Transaction (auth required) ─────────────────────────────────────────
    {
        "name": "process_purchase_intent",
        "description": (
            "Process a natural-language purchase intent through the full pipeline: "
            "parse → discover → rank → create transaction. Returns ranked candidates "
            "with deterministic scores and a transaction_id for subsequent steps. "
            "`variants` lists the sizes or colours of a candidate, each with its own product_id. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Natural-language purchase intent (e.g. 'Buy organic honey under ₹500, deliver in 2 days')",
                    "maxLength": 2000,
                },
            },
            "required": ["message"],
        },
    },
    {
        "name": "select_product",
        "description": (
            "Select a product from the candidates returned by process_purchase_intent. "
            "Returns a policy preview. Can be called again to change the choice "
            "until a payment link exists. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {
                    "type": "string",
                    "description": "Transaction ID from process_purchase_intent",
                },
                "product_id": {
                    "type": "string",
                    "description": "Selected product's ID",
                },
                "merchant_id": {
                    "type": "string",
                    "description": "Merchant ID of the selected product",
                },
                "quantity": {
                    "type": "integer",
                    "description": "Units to buy (1-100). Defaults to the quantity in the original request",
                    "minimum": 1,
                    "maximum": 100,
                },
                "discount_code": {
                    "type": "string",
                    "description": "A code from the store or the buyer, if there is one",
                    "maxLength": 40,
                },
            },
            "required": ["transaction_id", "product_id", "merchant_id"],
        },
    },
    {
        "name": "create_order",
        "description": (
            "Order one or more known products of one store, without a search. Use the product IDs from "
            "discover_products or get_merchant_arm. Spending limits apply to the total. "
            "Returns a transaction_id for create_payment_link. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {
                    "type": "string",
                    "description": "The store that sells every product in the order",
                },
                "items": {
                    "type": "array",
                    "description": "Each product once, with the units to buy (1-100, 1 if left out)",
                    "minItems": 1,
                    "maxItems": MAX_LINES,
                    "items": {
                        "type": "object",
                        "properties": {
                            "product_id": {"type": "string"},
                            "quantity": {"type": "integer", "minimum": 1, "maximum": 100},
                        },
                        "required": ["product_id"],
                    },
                },
                "discount_code": {
                    "type": "string",
                    "description": "A code from the store or the buyer, if there is one",
                    "maxLength": 40,
                },
            },
            "required": ["merchant_id", "items"],
        },
    },
    {
        "name": "evaluate_policy",
        "description": (
            "Evaluate whether a purchase is allowed by the deterministic policy engine. "
            "Returns ALLOW, DENY, or NEEDS_APPROVAL with reason codes. "
            "The policy engine is a pure function — no LLM is involved. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {
                    "type": "string",
                    "description": "Merchant ID",
                },
                "product_id": {
                    "type": "string",
                    "description": "Product ID",
                },
                "amount_inr": {
                    "type": "integer",
                    "description": "Unit price × quantity in INR. The store's delivery fee is added to it, because limits cover it too",
                },
                "quantity": {
                    "type": "integer",
                    "description": "Units to buy. Defaults to 1",
                    "minimum": 1,
                    "maximum": 100,
                },
            },
            "required": ["merchant_id", "product_id", "amount_inr"],
        },
    },
    {
        "name": "approve_transaction",
        "description": (
            "Record buyer approval for a transaction that requires consent "
            "(NEEDS_APPROVAL from policy engine). Ask the buyer first: never call "
            "this without their explicit yes to this product and amount. The approver identity is derived "
            "from the authenticated JWT — never from this request. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {
                    "type": "string",
                    "description": "Transaction ID to approve",
                },
            },
            "required": ["transaction_id"],
        },
    },
    {
        "name": "set_delivery_address",
        "description": (
            "Set where an order is delivered (India only). Needed before a payment link can be "
            "created, unless the buyer has ordered before: then their last address is used. "
            "Ask the buyer for the address, never guess it. Can be changed until the order is sent. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {"type": "string", "description": "Transaction ID"},
                "recipient_name": {"type": "string", "description": "Who receives the parcel", "maxLength": 120},
                "phone": {"type": "string", "description": "10-digit Indian mobile number", "maxLength": 20},
                "line1": {"type": "string", "description": "House or flat, building, street", "maxLength": 120},
                "line2": {"type": "string", "description": "Area or landmark (optional)", "maxLength": 120},
                "city": {"type": "string", "description": "City or town", "maxLength": 120},
                "state": {"type": "string", "description": "State or union territory", "maxLength": 120},
                "postal_code": {"type": "string", "description": "6-digit PIN code", "maxLength": 10},
            },
            "required": ["transaction_id", "recipient_name", "phone", "line1", "city", "state", "postal_code"],
        },
    },
    {
        "name": "cancel_order",
        "description": (
            "Cancel an order that is not paid yet and close its payment link. "
            "A paid order needs request_refund instead. Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {"type": "string", "description": "Transaction ID to cancel"},
            },
            "required": ["transaction_id"],
        },
    },
    # ── Payment (auth required) ─────────────────────────────────────────────
    {
        "name": "create_payment_link",
        "description": (
            "Create a Razorpay Payment Link for the buyer to open and pay within 24 hours. "
            "Requires policy ALLOW and an authenticated buyer. Returns needs_approval "
            "instead of a link when the buyer must approve first, or the error ADDRESS_REQUIRED "
            "when set_delivery_address must be called first. Safe to repeat: "
            "the same transaction always returns the same link. "
            "The payment amount is verified server-side against the product database. "
            "No LLM is in this code path. Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {
                    "type": "string",
                    "description": "Transaction ID with a selected product",
                },
            },
            "required": ["transaction_id"],
        },
    },
    {
        "name": "verify_payment",
        "description": (
            "Check the payment status for a transaction. If the payment succeeded, "
            "transitions to RECEIPT_ISSUED. If the link closed unpaid, transitions to "
            "RECOVERY_PROPOSED. An unpaid link stays open. "
            "Unknown states are held — never silently retried. Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {
                    "type": "string",
                    "description": "Transaction ID to verify",
                },
            },
            "required": ["transaction_id"],
        },
    },
    {
        "name": "get_receipt",
        "description": (
            "Retrieve a machine-readable commerce receipt (v1.0) for a completed "
            "transaction. Includes buyer, merchant, line items, policy details, "
            "approval chain, payment evidence, and a SHA-256 integrity hash. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {
                    "type": "string",
                    "description": "Transaction ID",
                },
            },
            "required": ["transaction_id"],
        },
    },
    {
        "name": "request_refund",
        "description": (
            "Ask for the money back for a paid order, in full or in part. Ask the buyer first: "
            "an order can have only one refund. Status PROCESSED means it was paid at once under the "
            "merchant's policy; REQUESTED means the merchant decides. Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {"type": "string", "description": "Transaction ID of the paid order"},
                "reason": {"type": "string", "description": "What went wrong, for the merchant", "maxLength": 500},
                "amount_inr": {
                    "type": "integer", "description": "Leave out to ask for everything that was paid",
                    "minimum": 1, "maximum": MAX_NUMBER,
                },
            },
            "required": ["transaction_id", "reason"],
        },
    },
    # ── Audit (auth required) ───────────────────────────────────────────────
    {
        "name": "get_transaction",
        "description": (
            "Get full details of a specific transaction, including state, "
            "product, merchant, policy result, and payment status. "
            "Tenant-scoped: buyers see only their own transactions. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transaction_id": {
                    "type": "string",
                    "description": "Transaction ID",
                },
            },
            "required": ["transaction_id"],
        },
    },
    {
        "name": "list_transactions",
        "description": (
            "List the authenticated user's transactions. "
            "Tenant-scoped: buyers see only their own; merchants see their merchant's. "
            "Newest first, 50 at a time; `total` counts all of them. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {**PAGE},
            "required": [],
        },
    },
    {
        "name": "get_audit_timeline",
        "description": (
            "Retrieve the complete append-only audit trail for a transaction. "
            "Every material action — intent, discovery, policy decision, approval, "
            "payment, receipt — is recorded with actor, timestamp, and evidence. "
            "Authentication required."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "correlation_id": {
                    "type": "string",
                    "description": "Correlation ID (or transaction ID) to look up",
                },
            },
            "required": ["correlation_id"],
        },
    },
]

# Quick lookup by name
TOOLS_BY_NAME: dict[str, dict[str, Any]] = {t["name"]: t for t in TOOLS}

# Tools that do NOT require authentication
PUBLIC_TOOLS: set[str] = {"discover_products", "get_merchant_arm", "list_merchants"}
