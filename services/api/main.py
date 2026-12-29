"""
AgentSetu API — The authorization and interoperability layer for agentic commerce.
"""
import json
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import settings
from database import create_db_and_tables, engine
from routes import api_router
from services.demo_staff import start_demo_staff
from services.keep_awake import start_keep_awake
from services.payouts import start_automatic_payouts
from services.reconcile import start_payment_checks
from utils import background
from utils.rate_limit import limiter


# ── Phase 21: Structured logging ─────────────────────────────────────────────
class _JSONFormatter(logging.Formatter):
    """Emit one JSON object per log line for production log aggregators."""
    def format(self, record):
        log_obj = {
            "ts": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0]:
            log_obj["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_obj, default=str)


def _configure_logging():
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # Clear existing handlers to avoid double logging
    root.handlers.clear()
    handler = logging.StreamHandler()
    if settings.log_format == "json":
        handler.setFormatter(_JSONFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        ))
    root.addHandler(handler)


_configure_logging()
logger = logging.getLogger("agentsetu")

# ── Phase 21: Sentry integration (feature-flagged) ───────────────────────────
if settings.sentry_dsn:
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            # Everything not named here is collected by default, so new versions need a look at this list.
            data_collection={
                "user_info": False,
                "cookies": {"mode": "off"},
                "http_headers": {"request": {"mode": "allowlist", "terms": ["content-type", "content-length", "user-agent"]}},
                "http_bodies": [],
                "gen_ai": {"inputs": False, "outputs": False},
                "database_query_data": False,
                "stack_frame_variables": False,  # they hold addresses and passwords
            },
            traces_sample_rate=0.1 if settings.is_production else 1.0,
            integrations=[FastApiIntegration(), SqlalchemyIntegration()],
        )
        logger.info("Sentry initialized")
    except ImportError:
        logger.warning("sentry_dsn set but sentry-sdk not installed — skipping")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"AgentSetu API starting — mode={settings.app_mode} env={settings.environment}")
    if settings.payments_simulated:
        logger.warning("No Razorpay keys — payments are SIMULATED and no money moves")
    _ = settings.effective_secret_key  # fail at startup, not on the first login

    # N5 FIX: Skip create_all in production — trust Alembic exclusively
    if not settings.is_production:
        create_db_and_tables()
    else:
        logger.info("Production mode — skipping create_db_and_tables (use Alembic migrations)")
        issues = settings.validate_production()
        if issues:
            for issue in issues:
                logger.error(f"Production config issue: {issue}")
            raise RuntimeError(f"Production config validation failed: {issues}")

    # Seed demo merchants only in demo mode
    if settings.is_demo:
        try:
            seed_demo_merchants()
        except IntegrityError:
            logger.info("Demo merchants were seeded by another worker")

    jobs = [start_payment_checks(), start_automatic_payouts(), start_demo_staff(DEMO_STORES), start_keep_awake()]
    logger.info("AgentSetu API ready ✓")
    yield
    for job in jobs:
        if job:
            job.set()
    logger.info("AgentSetu API shutting down")


DEMO_STORES = ["organickart-01", "techmart-01", "spiceworld-01"]


def seed_demo_merchants():
    """Seed 3 demo merchants only if not already present. Demo mode only."""
    import os

    from sqlmodel import Session, select

    from arm.generator import get_or_generate_arm
    from models.merchant import Merchant, Product

    seed_file = os.path.join(os.path.dirname(__file__), "data", "seed_merchants.json")
    if not os.path.exists(seed_file):
        logger.warning("Seed file not found — skipping demo seed")
        return

    with open(seed_file) as f:
        merchants_data = json.load(f)

    with Session(engine) as session:
        for m_data in merchants_data:
            existing = session.exec(
                select(Merchant).where(Merchant.merchant_id == m_data["merchant_id"])
            ).first()
            if existing:
                continue

            merchant = Merchant(
                merchant_id=m_data["merchant_id"],
                name=m_data["merchant_name"],
                currency=m_data.get("currency", "INR"),
                description=m_data.get("description", ""),
                category=m_data.get("category", ""),
                max_autonomous_spend_inr=m_data.get("max_autonomous_spend_inr", 500),
                approval_threshold_inr=m_data.get("approval_threshold_inr", 1500),
                restricted_categories=json.dumps(m_data.get("restricted_categories", [])),
            )
            session.add(merchant)
            session.commit()

            for p_data in m_data.get("products", []):
                delivery = p_data.get("delivery_sla_days", [1, 3])
                product = Product(
                    product_id=p_data["product_id"],
                    merchant_id=merchant.merchant_id,
                    name=p_data["name"],
                    category=p_data["category"],
                    price_inr=int(p_data["price_inr"]),
                    inventory_count=p_data.get("inventory_count", 10),
                    availability=p_data.get("availability", True),
                    delivery_sla_days_min=delivery[0] if isinstance(delivery, list) else delivery,
                    delivery_sla_days_max=delivery[-1] if isinstance(delivery, list) else delivery,
                    return_policy=p_data.get("return_policy", "7_days"),
                    merchant_rating=float(p_data.get("merchant_rating", 4.0)),
                    description=p_data.get("description", ""),
                )
                session.add(product)

            session.commit()
            get_or_generate_arm(merchant.merchant_id, session)
            logger.info(f"[DEMO] Seeded merchant: {merchant.name}")


# ── App ───────────────────────────────────────────────────────────────────────
_openapi_tags = [
    {"name": "Auth", "description": "Authentication — signup, login, logout, token management"},
    {"name": "Discovery", "description": "Product and merchant discovery — deterministic registry search"},
    {"name": "Merchants", "description": "Merchant onboarding, ARM manifests, and policy management"},
    {"name": "Team", "description": "People who work for a store, and the links that let them join"},
    {"name": "Transactions", "description": "Transaction orchestration — intent → discovery → ranking → approval"},
    {"name": "Basket", "description": "Products put aside for later, one order per store"},
    {"name": "Wishlist", "description": "Products saved for later"},
    {"name": "Reviews", "description": "What buyers think of products they received"},
    {"name": "Buyers", "description": "Buyer spending limits and blocked merchants or categories"},
    {"name": "Agents", "description": "Keys that let an AI agent shop within limits of its own"},
    {"name": "Refunds", "description": "Refund requests and merchant decisions"},
    {"name": "Payments", "description": "Payment gate — policy → capability → Razorpay (server-side only)"},
    {"name": "Payouts", "description": "What the platform owes its stores"},
    {"name": "Audit", "description": "Audit trail — every material agent and money action is recorded"},
    {"name": "Webhooks", "description": "Payment provider webhook handlers (Razorpay)"},
    {"name": "Health", "description": "Liveness and readiness probes"},
    {"name": "MCP", "description": "Model Context Protocol — tool definitions for AI agent integration"},
    {"name": "Analytics", "description": "Merchant analytics — transaction stats, visibility score, and insights"},
]

app = FastAPI(
    title="AgentSetu API",
    description=(
        "The authorization and interoperability layer for AI-native agentic commerce.\n\n"
        "**Core invariants:**\n"
        "- LLM NEVER authorizes money movement — deterministic policy is the final gate\n"
        "- Every financial action is auditable and idempotent\n"
        "- Identity is always derived from authenticated context\n"
        "- All errors use the standard `{error: {code, message, request_id, details}}` envelope"
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_tags=_openapi_tags,
)

# Rate limiter
app.state.limiter = limiter


# ── Phase 14: Consistent error responses ─────────────────────────────────────
_STATUS_CODES = {
    400: "VALIDATION_ERROR", 401: "AUTH_REQUIRED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 413: "PAYLOAD_TOO_LARGE", 422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


def _error_response(
    request: Request, status_code: int, code: str, message: str,
    details: dict | None = None, headers: dict | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or f"req_{uuid.uuid4().hex[:8]}"
    return JSONResponse(
        status_code=status_code,
        content={"error": {
            "code": code, "message": message, "request_id": request_id, "details": details or {},
        }},
        headers=headers,
    )


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return _error_response(
        request, 429, "RATE_LIMITED", "Too many requests. Please wait a minute and try again.",
        {"limit": str(exc.detail)}, {"Retry-After": "60"},
    )


async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Render every HTTP error, structured or plain, in the standard envelope."""
    headers = dict(exc.headers) if exc.headers else None
    detail: object = exc.detail
    if isinstance(detail, dict) and "error" in detail:
        error = detail["error"]
        return _error_response(
            request, exc.status_code, error.get("code", "SERVER_ERROR"), error.get("message", ""),
            error.get("details"), headers,
        )
    return _error_response(
        request, exc.status_code, _STATUS_CODES.get(exc.status_code, "SERVER_ERROR"), str(detail), headers=headers,
    )


async def _validation_exception_handler(request: Request, exc: RequestValidationError):
    """The submitted value is left out: it could be a password."""
    errors = [
        {
            "loc": list(e.get("loc", [])),
            "msg": e.get("msg", "invalid").removeprefix("Value error, "),
            "type": e.get("type", ""),
        }
        for e in exc.errors()
    ]
    # Our own validators already write a full sentence; the others need the field name.
    message = "; ".join(
        e["msg"] if e["type"] == "value_error" else f"{'.'.join(str(loc) for loc in e['loc'][1:]) or 'request'}: {e['msg']}"
        for e in errors
    )
    return _error_response(request, 422, "VALIDATION_ERROR", message, {"validation_errors": errors})


app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)  # type: ignore[arg-type]
app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, _validation_exception_handler)  # type: ignore[arg-type]


# ── Request bodies ───────────────────────────────────────────────────────────
MAX_BODY_BYTES = 1_048_576


def _unstorable(value: object) -> bool:
    """True if parsed JSON holds text no database column can store: a NUL, or half of an emoji."""
    waiting = [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, str):
            if re.search("[\x00\ud800-\udfff]", item):
                return True
        elif isinstance(item, dict):
            waiting += [*item.keys(), *item.values()]
        elif isinstance(item, list):
            waiting += item
    return False


class RequestGuard:
    """
    Reads the whole body before anything else does. It refuses one that is too
    large, also when no Content-Length announced it, and text that cannot be stored.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request, body, more = Request(scope), bytearray(), True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                async def gone(message=message):
                    return message
                return await self.app(scope, gone, send)
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                response = _error_response(request, 413, "PAYLOAD_TOO_LARGE", "Request body exceeds 1 MB limit.")
                return await response(scope, receive, send)

        bad = "\x00" in scope["path"] or b"%00" in scope["query_string"]
        if re.search(rb"\\u(0000|d[89a-f])", body, re.I):  # rare, so other bodies are not parsed twice
            try:
                bad = bad or _unstorable(json.loads(body))
            except (ValueError, RecursionError):
                pass  # not JSON: the route says so
        if bad:
            response = _error_response(request, 422, "VALIDATION_ERROR", "The text contains characters that cannot be used.")
            return await response(scope, receive, send)

        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(RequestGuard)  # added first, so its answers still get the headers below


# ── Request ID + Security Headers + Logging middleware ────────────────────────
_access_logger = logging.getLogger("agentsetu.access")


@app.middleware("http")
async def add_request_id_and_security_headers(request: Request, call_next):
    # Only accept an ID that is safe to write to logs and headers.
    supplied = request.headers.get("X-Request-ID", "")
    request_id = supplied if re.fullmatch(r"[\w.\-]{1,64}", supplied) else f"req_{uuid.uuid4().hex[:8]}"
    request.state.request_id = request_id
    started = time.monotonic()

    content_length = request.headers.get("content-length", "0")
    if not content_length.isdecimal():
        response = _error_response(request, 400, "VALIDATION_ERROR", "Invalid Content-Length header.")
    elif int(content_length) > MAX_BODY_BYTES:
        response = _error_response(request, 413, "PAYLOAD_TOO_LARGE", "Request body exceeds 1 MB limit.")
    else:
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.exception("Unhandled error on %s %s (%s)", request.method, request.url.path, request_id)
            if settings.sentry_dsn:
                import sentry_sdk
                sentry_sdk.capture_exception(exc)
            response = _error_response(
                request, 500, "SERVER_ERROR", "Something went wrong on our side. Please try again.",
            )

    response.headers["X-Request-ID"] = request_id
    # Phase 14 / Phase 23: Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "0"  # disabled; CSP is the real defense
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    # Phase 21: Access logging — skip health probes to reduce noise
    path = request.url.path
    if path not in ("/", "/health", "/ready"):
        background.used()
    if path not in ("/health", "/ready"):
        latency_ms = round((time.monotonic() - started) * 1000, 1)
        _access_logger.info("%s %s %s %sms %s", request.method, path, response.status_code, latency_ms, request_id)
    return response


# Added last so it is outermost: error responses need CORS headers too, or the
# browser hides them from the web app. Wildcard origin only in demo mode (N6), and
# never with credentials: the API uses bearer tokens, not cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.is_demo else settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    expose_headers=["X-Request-ID", "X-Total-Count", "Retry-After"],
)


# ── Routes ────────────────────────────────────────────────────────────────────
app.include_router(api_router, prefix="/v1")


# ── Health endpoints ──────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"])
async def health():
    """Liveness probe."""
    return {
        "status": "ok",
        "service": "agentsetu-api",
        "version": "1.0.0",
        "mode": settings.app_mode,
        "payments": "simulated" if settings.payments_simulated else "razorpay",
        "demo_login": settings.is_demo,
        "email": settings.email_configured,
    }


@app.get("/ready", tags=["Health"])
def ready():
    """Readiness probe — checks DB connectivity."""
    from sqlmodel import Session, text
    try:
        with Session(engine) as session:
            session.exec(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        logger.exception("Readiness check failed")
        db_status = "error"  # details can contain the connection string

    is_ready = db_status == "ok"
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content={
            "status": "ready" if is_ready else "not_ready",
            "checks": {"database": db_status},
        },
    )


@app.get("/", tags=["Health"])
async def root():
    return {
        "name": "AgentSetu API",
        "tagline": "The authorization and interoperability layer for agentic commerce",
        "version": "1.0.0",
        "mode": settings.app_mode,
        "docs": "/docs",
    }
