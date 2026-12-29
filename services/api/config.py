"""
Application configuration — loaded from environment variables.
Never hard-code secrets. Use .env for local dev, managed secrets in production.
"""

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEMO_RAZORPAY_KEY = "rzp_test_demo"
DEMO_WEBHOOK_SECRET = "demo_webhook"
DEMO_LLM_KEY = "sk-demo"


def with_driver(url: str) -> str:
    """Name the PostgreSQL driver we install. Otherwise the SQLAlchemy version decides which one it looks for."""
    scheme, separator, rest = url.partition("://")
    return f"postgresql+psycopg2://{rest}" if separator and scheme in ("postgres", "postgresql") else url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    # ── App ──────────────────────────────────────────────────────────────────
    app_mode: str = "demo"          # demo | sandbox | production
    environment: str = "development"
    # Render sets RENDER_EXTERNAL_URL by itself.
    base_url: str = Field(default="http://localhost:8000", validation_alias=AliasChoices("base_url", "render_external_url"))
    frontend_url: str = ""          # Where buyers use the web app; defaults to the first CORS origin
    cors_origins: str = "http://localhost:3000,http://localhost:3001"
    secret_key: str = ""            # MUST be set in production — see validation below
    access_token_expire_minutes: int = 60 * 24  # 24 h

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = "sqlite:///./agentsetu.db"

    # ── Redis (optional) ─────────────────────────────────────────────────────
    redis_url: str = ""

    # ── Razorpay ─────────────────────────────────────────────────────────────
    razorpay_key_id: str = DEMO_RAZORPAY_KEY
    razorpay_key_secret: str = "demo_secret"
    razorpay_webhook_secret: str = DEMO_WEBHOOK_SECRET
    razorpay_webhook_base_url: str = ""     # Phase 8: separate URL for webhooks (public-facing)
    razorpay_payment_callback_url: str = ""  # M9: browser redirect after payment (frontend URL)
    payment_check_minutes: int = 5  # how often to ask about unpaid orders, in case a webhook was missed; 0 = never
    jobs_idle_minutes: int = 0  # pause background jobs when nobody used the API for this long; 0 = never
    # "8-24": call the own address during these hours in India, so that a free host does not stop the API; empty = never
    awake_hours: str = Field(default="", pattern=r"^$|^([01]?\d|2[0-3])-([1-9]|1\d|2[0-4])$")
    payout_hold_days: int = 7  # a store's money can be paid out this long after it sent the order
    platform_fee_percent: float = Field(default=2, ge=0, le=50)  # kept from each order; a change affects new orders only
    automatic_payouts: bool = True  # with test money only, see payouts_automatic
    razorpay_oauth_client_id: str = ""
    razorpay_oauth_client_secret: str = ""

    # ── LLM (OpenAI-compatible: OpenAI, Groq, Together, etc.) ───────────────
    openai_api_key: str = DEMO_LLM_KEY
    openai_base_url: str = ""         # Empty = OpenAI default. Groq: https://api.groq.com/openai/v1
    openai_model: str = "gpt-4o-mini"

    # ── Email (optional; any SMTP provider) ──────────────────────────────────
    smtp_host: str = ""
    smtp_port: int = 587              # 587 = STARTTLS, 465 = TLS from the start
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True        # Turn off only for a mail server on this machine
    email_from: str = ""              # e.g. "AgentSetu <orders@example.com>"
    email_file_dir: str = ""          # Development: save emails here instead of sending them

    # ── Encryption (bank account numbers) ────────────────────────────────────
    encryption_key: str = ""          # empty = derived from SECRET_KEY

    # ── Observability ────────────────────────────────────────────────────────
    sentry_dsn: str = ""
    log_format: str = "text"  # "text" | "json" — use "json" in production

    # ── Scoring weights ───────────────────────────────────────────────────────
    score_weight_price: float = 0.45
    score_weight_delivery: float = 0.25
    score_weight_rating: float = 0.20
    score_weight_policy: float = 0.10

    # ── Derived ──────────────────────────────────────────────────────────────
    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @field_validator("database_url")
    @classmethod
    def _name_the_driver(cls, value: str) -> str:
        return with_driver(value)

    @property
    def is_demo(self) -> bool:
        return self.app_mode == "demo"

    @property
    def is_production(self) -> bool:
        return self.app_mode == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def razorpay_is_live(self) -> bool:
        return self.razorpay_key_id.startswith("rzp_live_")

    @property
    def razorpay_configured(self) -> bool:
        """False for the built-in demo key and the .env.example placeholder."""
        key = self.razorpay_key_id
        return bool(key) and key != DEMO_RAZORPAY_KEY and "XXXX" not in key

    @property
    def payments_simulated(self) -> bool:
        """Demo mode without Razorpay keys uses a local stand-in for the provider.
        Never true outside demo mode, so real deployments cannot fake a payment."""
        return self.is_demo and not self.razorpay_configured

    @property
    def payouts_automatic(self) -> bool:
        """With simulated or test payments there is no real money to transfer, so the bank is simulated too.
        Otherwise a person makes each transfer."""
        return self.automatic_payouts and self.is_demo and not self.razorpay_is_live

    @property
    def llm_configured(self) -> bool:
        key = self.openai_api_key
        return bool(key) and key != DEMO_LLM_KEY and "XXXX" not in key

    @property
    def email_sender(self) -> str:
        """The username is the address at many providers, so it is a sensible default."""
        return self.email_from or (self.smtp_username if "@" in self.smtp_username else "agentsetu@localhost")

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host or self.email_file_dir)

    @property
    def effective_frontend_url(self) -> str:
        origins = self.cors_origins_list
        return (self.frontend_url or (origins[0] if origins else "http://localhost:3000")).rstrip("/")

    @property
    def razorpay_callback_url(self) -> str:
        """M9 FIX: callback_url = browser redirect for buyer AFTER payment (frontend page).
        This is NOT the webhook endpoint — webhooks are configured in the Razorpay Dashboard."""
        if self.razorpay_payment_callback_url:
            return self.razorpay_payment_callback_url
        return f"{self.effective_frontend_url}/payment/callback"

    @property
    def razorpay_webhook_url(self) -> str:
        """The server-side webhook endpoint URL (for Razorpay Dashboard configuration)."""
        base = self.razorpay_webhook_base_url or self.base_url
        return f"{base}/v1/webhooks/razorpay"

    @property
    def effective_secret_key(self) -> str:
        """The configured key, or a well-known one for local demos only.
        The fallback is public, so anyone could sign tokens with it."""
        if self.secret_key:
            return self.secret_key
        if not self.is_demo:
            raise ValueError(f"SECRET_KEY must be set in {self.app_mode}")
        return "dev-only-insecure-key-change-before-prod"

    def validate_production(self) -> list[str]:
        """Return list of missing required production config."""
        issues = []
        if not self.secret_key:
            issues.append("SECRET_KEY not set")
        if not self.razorpay_configured:
            issues.append("RAZORPAY_KEY_ID is still demo value")
        if self.razorpay_webhook_secret in ("", DEMO_WEBHOOK_SECRET) or "XXXX" in self.razorpay_webhook_secret:
            # With a guessable secret anyone could forge a "payment received" webhook.
            issues.append("RAZORPAY_WEBHOOK_SECRET is still demo value")
        if self.email_file_dir:
            issues.append("EMAIL_FILE_DIR is for development: it saves password reset links on disk")
        if self.smtp_host and self.email_sender.endswith("@localhost"):
            issues.append("EMAIL_FROM not set")
        if not self.llm_configured:
            issues.append("OPENAI_API_KEY is still demo value")
        if not self.cors_origins_list or all("localhost" in o for o in self.cors_origins_list):
            issues.append("CORS_ORIGINS still set to localhost")
        return issues


settings = Settings()
