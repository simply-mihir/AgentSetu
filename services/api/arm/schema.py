"""
ARM (Agent-Readable Manifest) schema definitions.
arm-0.2: Added manifest_id, generated_at, manifest_hash, removed payment_link_id
from product-level data (internal implementation detail).
"""
import hashlib
import json
import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from utils.time import utc_now


class ARMProduct(BaseModel):
    product_id: str
    name: str
    category: str
    price_inr: int
    inventory_count: int
    availability: bool
    delivery_sla_days: list[int]  # [min, max]
    return_policy: str
    merchant_rating: float  # used for ranking; starts at 4 and moves with reviews
    review_count: int = 0
    review_average: float | None = None
    description: str = ""
    # Products with the same group_id are sizes or colours of one thing; `options` says which.
    group_id: str | None = None
    options: dict[str, str] = {}
    # Phase 9: payment_link_id REMOVED from ARM products.
    # It is an internal Razorpay reference that must never leak into the manifest.
    # The payment provider info lives at manifest level only.


class ARMPolicies(BaseModel):
    max_autonomous_spend_inr: int = 500
    approval_required_above_inr: int = 500  # the buyer must approve anything above this
    max_order_inr: int = 1500               # refused above this, even with approval
    restricted_categories: list[str] = []
    refund_authority: str = "human_only"
    delivery_fee_inr: int = 0               # added once per order
    free_delivery_from_inr: int | None = None


class ARMMerchant(BaseModel):
    id: str
    name: str
    currency: str = "INR"
    description: str = ""
    category: str = ""


class ARMManifest(BaseModel):
    schema_version: str = "arm-0.2"
    manifest_id: str = Field(default_factory=lambda: f"arm_{uuid.uuid4().hex[:12]}")
    generated_at: str = Field(default_factory=lambda: utc_now().isoformat() + "Z")
    manifest_hash: str = ""     # Computed after serialization
    merchant: ARMMerchant
    products: list[ARMProduct]
    policies: ARMPolicies
    payment: dict = Field(default_factory=lambda: {
        "provider": "razorpay",
        "type": "payment_link"
    })

    def compute_hash(self) -> str:
        """Compute SHA-256 hash of manifest content (excluding per-generation fields)."""
        data = self.model_dump()
        data.pop("manifest_hash", None)
        data.pop("manifest_id", None)   # unique per generation
        data.pop("generated_at", None)  # timestamp per generation
        return hashlib.sha256(
            json.dumps(data, sort_keys=True, default=str).encode()
        ).hexdigest()


def _stripped(value: str) -> str:
    if not value.strip():
        raise ValueError("An option needs a name and a value")
    return value.strip()


GST_PERCENTS = (0, 0.25, 1.5, 3, 5, 12, 18, 28, 40)


def _known_rate(value: float) -> float:
    if value not in GST_PERCENTS:
        raise ValueError(f"The GST rate must be one of {', '.join(f'{p:g}' for p in GST_PERCENTS)}")
    return value


GstPercent = Annotated[float, AfterValidator(_known_rate)]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
Rupees = Annotated[int, Field(ge=0, le=10_000_000)]
# Lists show options as "Size: M, Colour: Red".
OptionText = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[^,:]*$"), AfterValidator(_stripped)]
Categories = Annotated[list[str], Field(max_length=200)]
# Shown as an <img> in the web app, so only real web addresses are accepted.
ImageUrl = Annotated[str, Field(max_length=2000, pattern=r"^(https?://\S+)?$")]

# These would be shadowed by routes with the same path.
RESERVED_MERCHANT_IDS = {"mine", "import"}


def _clean_categories(categories: list[str]) -> list[str]:
    return sorted({c.strip().lower() for c in categories if c.strip()})


class MerchantImportRequest(BaseModel):
    """Policy fields left out keep their current value when a merchant is re-imported."""
    merchant_id: Identifier
    merchant_name: str = Field(min_length=1, max_length=200)
    currency: Literal["INR"] = "INR"
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="", max_length=60)
    logo_url: ImageUrl = ""
    max_autonomous_spend_inr: Rupees | None = None
    approval_threshold_inr: Rupees | None = None
    restricted_categories: Categories | None = None
    # Validated one at a time with ProductInput, so one bad row does not reject the rest.
    products: list[dict] = Field(max_length=2000)

    @field_validator("merchant_id")
    @classmethod
    def _not_reserved(cls, value: str) -> str:
        if value.lower() in RESERVED_MERCHANT_IDS:
            raise ValueError("This merchant ID is reserved")
        return value


class ProductInput(BaseModel):
    product_id: Identifier
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=60)
    price_inr: int = Field(gt=0, le=10_000_000)
    inventory_count: int = Field(default=10, ge=0, le=10_000_000)
    availability: bool = True
    delivery_sla_days: list[int] = Field(default=[1, 3], min_length=1, max_length=2)
    return_policy: str = Field(default="7_days", max_length=50)
    merchant_rating: float = Field(default=4.0, ge=0, le=5)
    description: str = Field(default="", max_length=2000)
    image_url: ImageUrl = ""
    # Sizes and colours are products of their own. The same group_id ties them together.
    group_id: Identifier | None = None
    options: dict[OptionText, OptionText] = Field(default={}, max_length=5)
    # Prices include GST. Without a rate, the store's default counts.
    gst_percent: GstPercent | None = None
    hsn_code: str = Field(default="", pattern=r"^(\d{4}|\d{6}|\d{8})?$")

    @field_validator("name", "category", mode="before")
    @classmethod
    def _strip(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("delivery_sla_days", mode="before")
    @classmethod
    def _delivery_as_range(cls, value):
        return [value, value] if isinstance(value, int) else value

    @field_validator("delivery_sla_days")
    @classmethod
    def _delivery_ordered(cls, value: list[int]) -> list[int]:
        low, high = value[0], value[-1]
        if not 0 <= low <= high <= 365:
            raise ValueError("Delivery days must be [min, max] between 0 and 365")
        return [low, high]

    @model_validator(mode="after")
    def _options_need_a_group(self):
        if bool(self.group_id) != bool(self.options):
            raise ValueError("Give both group_id and options, or neither")
        return self


class MerchantUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=60)
    logo_url: ImageUrl | None = None
    is_active: bool | None = None


class PolicyUpdateRequest(BaseModel):
    max_autonomous_spend_inr: Rupees
    approval_threshold_inr: Rupees
    restricted_categories: Categories = []
    refund_authority: str = "human_only"

    @field_validator("restricted_categories")
    @classmethod
    def _clean(cls, value: list[str]) -> list[str]:
        return _clean_categories(value)

    @field_validator("refund_authority")
    @classmethod
    def _known_authority(cls, value: str) -> str:
        """Only the exact value enables automatic refunds. Anything else means a person decides."""
        return "agent_allowed" if value == "agent_allowed" else "human_only"

    @model_validator(mode="after")
    def _ordered(self):
        if self.approval_threshold_inr < self.max_autonomous_spend_inr:
            raise ValueError("The approval threshold must be at least the autonomous spend limit")
        return self
