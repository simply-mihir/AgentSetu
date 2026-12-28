# Import all models so SQLModel metadata registers them for migrations.
from models.agent_key import AgentKey, AgentOrder  # noqa: F401
from models.audit import AuditEvent, AuditSeal  # noqa: F401
from models.capability import AuthorizationCapability, CapabilityStatus  # noqa: F401
from models.charges import DiscountCode, OrderCharges, StoreCharges  # noqa: F401
from models.closed_store import ClosedStore  # noqa: F401
from models.delivery import Delivery, DeliveryStatus  # noqa: F401
from models.demo_store import DemoStore  # noqa: F401
from models.email_token import EmailToken, EmailTokenPurpose  # noqa: F401
from models.idempotency import IdempotencyRecord  # noqa: F401
from models.image import Image  # noqa: F401
from models.merchant import Merchant, Product  # noqa: F401
from models.merchant_invite import MerchantInvite  # noqa: F401
from models.merchant_user import MerchantUser, MerchantUserRole  # noqa: F401
from models.order_line import BasketItem, OrderLine  # noqa: F401
from models.payout import OrderFee, Payout, PayoutAccount  # noqa: F401
from models.product_option import ProductOption  # noqa: F401
from models.refresh_token import RefreshToken  # noqa: F401
from models.refund import Refund, RefundStatus  # noqa: F401
from models.review import ProductRating, Review, WishlistItem  # noqa: F401
from models.stock_alert import StockAlert  # noqa: F401
from models.tax import ProductTax, StoreTax, TaxDocument  # noqa: F401
from models.transaction import Transaction, TransactionState  # noqa: F401
from models.two_step import RecoveryCode, TwoStep  # noqa: F401
from models.user import BuyerProfile, User, UserRole, UserStatus  # noqa: F401
from models.webhook import WebhookEvent  # noqa: F401
