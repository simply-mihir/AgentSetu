"""
Razorpay adapter: payment links, refunds, and webhook signatures.

In demo mode without Razorpay keys nothing leaves the machine: links point at the
web app's simulator page, which reports the outcome through
POST /v1/payments/simulate/{transaction_id}.
"""
import hashlib
import hmac
import logging
import time
import uuid
from dataclasses import dataclass
from enum import Enum

import razorpay

from config import settings

logger = logging.getLogger(__name__)

# Seconds. A buyer is waiting and a database row is locked meanwhile.
REQUEST_TIMEOUT = 15
# Seconds. An unpaid link holds a price, but no stock, so it must not stay payable for ever.
LINK_LIFETIME = 24 * 60 * 60


class PaymentStatus(str, Enum):
    CREATED = "created"
    PENDING = "pending"
    PAID = "paid"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass
class PaymentLinkResult:
    success: bool
    payment_link_id: str | None = None
    payment_link_url: str | None = None
    amount_inr: int | None = None
    status: PaymentStatus = PaymentStatus.UNKNOWN
    payment_id: str | None = None  # set once paid; needed for refunds
    error: str | None = None
    raw: dict | None = None


@dataclass
class RefundResult:
    success: bool
    refund_id: str | None = None
    amount_inr: int | None = None  # set when an earlier attempt had already paid
    error: str | None = None


class RazorpayAdapter:
    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            # Phase 8: Validate key safety before initializing client
            self._validate_key_safety()
            self._client = razorpay.Client(
                auth=(settings.razorpay_key_id, settings.razorpay_key_secret)
            )
        return self._client

    def _validate_key_safety(self):
        """Phase 8: Prevent live keys in non-production environments."""
        if settings.razorpay_is_live and not settings.is_production:
            raise RuntimeError(
                "SECURITY: Razorpay LIVE keys detected in non-production mode. "
                "Set APP_MODE=production or use test keys (rzp_test_*)."
            )

    def create_payment_link(
        self,
        amount_inr: int,
        merchant_name: str,
        product_name: str,
        transaction_id: str,
        description: str = "",
        reference_id: str | None = None,
    ) -> PaymentLinkResult:
        """
        Create a Razorpay Payment Link.
        Amount is in INR (converted to paise internally).
        """
        if settings.payments_simulated:
            return PaymentLinkResult(
                success=True,
                payment_link_id=f"plink_sim_{uuid.uuid4().hex[:12]}",
                payment_link_url=f"{settings.effective_frontend_url}/payment/simulate?txn={transaction_id}",
                amount_inr=amount_inr,
                status=PaymentStatus.CREATED,
            )

        amount_paise = amount_inr * 100
        ref_id = reference_id or transaction_id

        payload = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "expire_by": int(time.time()) + LINK_LIFETIME,
            "description": description or f"AgentSetu: {product_name} from {merchant_name}",
            "reference_id": ref_id,
            "notify": {"sms": False, "email": False},
            "reminder_enable": False,
            "notes": {
                "transaction_id": transaction_id,
                "merchant_name": merchant_name,
                "product_name": product_name,
                "source": "agentsetu",
            },
            "callback_url": f"{settings.razorpay_callback_url}?txn={transaction_id}",
            "callback_method": "get",
        }

        try:
            resp = self.client.payment_link.create(payload, timeout=REQUEST_TIMEOUT)
            return PaymentLinkResult(
                success=True,
                payment_link_id=resp.get("id"),
                payment_link_url=resp.get("short_url"),
                amount_inr=amount_inr,
                status=self.map_rzp_status(resp.get("status", "created")),
                raw=resp,
            )
        except Exception as e:
            logger.error(f"Razorpay payment link creation failed: {e}")
            return PaymentLinkResult(
                success=False,
                error=str(e),
                status=PaymentStatus.FAILED,
            )

    def fetch_payment_link(self, payment_link_id: str) -> PaymentLinkResult:
        """Fetch current status of a payment link."""
        if payment_link_id.startswith("plink_sim_"):
            # The simulator writes its outcome to the database, so "open" is all there is to say.
            return PaymentLinkResult(success=True, payment_link_id=payment_link_id, status=PaymentStatus.CREATED)
        try:
            resp = self.client.payment_link.fetch(payment_link_id, timeout=REQUEST_TIMEOUT)
            status = self.map_rzp_status(resp.get("status", "unknown"))
            paid: dict = next(
                (p for p in resp.get("payments") or [] if p.get("status") == "captured"), {},
            )
            return PaymentLinkResult(
                success=True,
                payment_link_id=payment_link_id,
                payment_link_url=resp.get("short_url"),
                amount_inr=(resp.get("amount_paid") or resp.get("amount") or 0) // 100,
                status=status,
                payment_id=paid.get("payment_id"),
                raw=resp,
            )
        except Exception as e:
            logger.error(f"Razorpay payment link fetch failed: {e}")
            return PaymentLinkResult(
                success=False,
                payment_link_id=payment_link_id,
                error=str(e),
                status=PaymentStatus.UNKNOWN,
            )

    def cancel_payment_link(self, payment_link_id: str) -> bool:
        """Cancel a payment link. False means it may still be payable."""
        if payment_link_id.startswith("plink_sim_"):
            return True
        try:
            self.client.payment_link.cancel(payment_link_id, timeout=REQUEST_TIMEOUT)
            return True
        except Exception as e:
            logger.error(f"Razorpay cancel failed: {e}")
            return False

    def refund_payment(self, payment_id: str | None, amount_inr: int, reference: str) -> RefundResult:
        """
        Refund all or part of a captured payment. `reference` identifies the refund:
        if an earlier attempt went through although we never got the answer, that
        refund is returned and nothing is paid twice.
        """
        if not payment_id:
            return RefundResult(success=False, error="No captured payment found for this order")
        if payment_id.startswith("pay_sim_"):
            return RefundResult(success=True, refund_id=f"rfnd_sim_{uuid.uuid4().hex[:12]}")
        try:
            for earlier in self.client.payment.fetch_multiple_refund(payment_id, timeout=REQUEST_TIMEOUT)["items"]:
                # Razorpay sends empty notes as a list.
                if dict(earlier.get("notes") or {}).get("refund_id") == reference and earlier["status"] != "failed":
                    return RefundResult(success=True, refund_id=earlier["id"], amount_inr=earlier["amount"] // 100)
            resp = self.client.payment.refund(
                payment_id, {"amount": amount_inr * 100, "notes": {"refund_id": reference}}, timeout=REQUEST_TIMEOUT,
            )
            return RefundResult(success=True, refund_id=resp.get("id"))
        except Exception as e:
            logger.error(f"Razorpay refund failed: {e}")
            return RefundResult(success=False, error=str(e))

    def verify_webhook_signature(self, body: bytes, signature: str) -> bool:
        """Validate Razorpay webhook HMAC-SHA256 signature."""
        try:
            expected = hmac.new(
                settings.razorpay_webhook_secret.encode(),
                body,
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(expected, signature)
        except Exception:
            return False

    def map_rzp_status(self, rzp_status: str) -> PaymentStatus:
        """Map payment-link and payment statuses to ours."""
        mapping = {
            "created": PaymentStatus.CREATED,
            "issued": PaymentStatus.CREATED,
            "pending": PaymentStatus.PENDING,
            "authorized": PaymentStatus.PENDING,
            "partially_paid": PaymentStatus.PENDING,
            "captured": PaymentStatus.PAID,
            "failed": PaymentStatus.FAILED,
            "paid": PaymentStatus.PAID,
            "cancelled": PaymentStatus.CANCELLED,
            "expired": PaymentStatus.EXPIRED,
        }
        return mapping.get(rzp_status, PaymentStatus.UNKNOWN)


# Singleton
razorpay_adapter = RazorpayAdapter()
