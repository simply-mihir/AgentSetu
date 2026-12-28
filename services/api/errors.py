"""
Consistent error responses.
Every API error returns: {"error": {"code", "message", "request_id", "details"}}

Raise `APIError` anywhere in a request; main.py adds the request ID and renders it.
"""
from fastapi import HTTPException


class APIError(HTTPException):
    """An error with a stable machine-readable code and a message fit for users."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(
            status_code=status_code,
            detail={"error": {"code": code, "message": message, "details": details or {}}},
            headers=headers,
        )
        self.code = code
        self.message = message
        self.details = details or {}

    def __str__(self) -> str:
        return self.message


# Standard error codes
class ErrorCode:
    AUTH_REQUIRED = "AUTH_REQUIRED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    VALIDATION = "VALIDATION_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    INVALID_STATE = "INVALID_STATE"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"

    # Merchant / product
    MERCHANT_NOT_FOUND = "MERCHANT_NOT_FOUND"
    MERCHANT_INACTIVE = "MERCHANT_INACTIVE"
    PRODUCT_NOT_FOUND = "PRODUCT_NOT_FOUND"
    PRODUCT_UNAVAILABLE = "PRODUCT_UNAVAILABLE"
    INVENTORY_CHANGED = "INVENTORY_CHANGED"
    PRICE_CHANGED = "PRICE_CHANGED"
    DISCOUNT_INVALID = "DISCOUNT_INVALID"

    # Policy
    POLICY_BLOCKED = "POLICY_BLOCKED"
    OVER_AUTO_LIMIT = "OVER_AUTO_LIMIT"
    RESTRICTED_CATEGORY = "RESTRICTED_CATEGORY"
    BUYER_APPROVAL_REQUIRED = "BUYER_APPROVAL_REQUIRED"

    # Capability
    CAPABILITY_NOT_FOUND = "CAPABILITY_NOT_FOUND"
    CAPABILITY_EXPIRED = "CAPABILITY_EXPIRED"
    CAPABILITY_CONSUMED = "CAPABILITY_CONSUMED"
    CAPABILITY_REVOKED = "CAPABILITY_REVOKED"
    CAPABILITY_AMOUNT_MISMATCH = "CAPABILITY_AMOUNT_MISMATCH"
    CAPABILITY_TRANSACTION_MISMATCH = "CAPABILITY_TRANSACTION_MISMATCH"
    CAPABILITY_MERCHANT_MISMATCH = "CAPABILITY_MERCHANT_MISMATCH"

    # Payment
    PAYMENT_FAILED = "PAYMENT_FAILED"
    PAYMENT_UNKNOWN = "PAYMENT_UNKNOWN"
    PAYMENT_LINK_EXPIRED = "PAYMENT_LINK_EXPIRED"
    ALREADY_PAID = "ALREADY_PAID"
    CANCEL_FAILED = "CANCEL_FAILED"

    # Delivery
    ADDRESS_REQUIRED = "ADDRESS_REQUIRED"

    # Refunds
    REFUND_EXISTS = "REFUND_EXISTS"
    REFUND_NOT_ALLOWED = "REFUND_NOT_ALLOWED"
    REFUND_FAILED = "REFUND_FAILED"

    # Webhook
    WEBHOOK_INVALID = "WEBHOOK_INVALID"
    WEBHOOK_DUPLICATE = "WEBHOOK_DUPLICATE"

    # ARM
    ARM_INVALID = "ARM_INVALID"
