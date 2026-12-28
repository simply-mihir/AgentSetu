# AgentSetu — Development Guide

## Prerequisites

- Python 3.12+
- Node.js 20.9+ (for the web app)
- Optional: Razorpay test keys ([dashboard.razorpay.com/app/keys](https://dashboard.razorpay.com/app/keys)). Without them, demo payments are simulated
- Optional: an OpenAI-compatible key. Without it, built-in rules parse requests

---

## Setup

### Backend

```bash
cd services/api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your keys

uvicorn main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### Frontend

```bash
cd apps/web
npm install
npm run dev
```

App: http://localhost:3000

### Docker (everything)

```bash
docker compose up --build
# Web app: http://localhost:3000 · API: http://localhost:8000
# Ports taken? WEB_PORT=3002 API_PORT=8002 docker compose up --build
```

---

## Testing

```bash
cd services/api
source .venv/bin/activate
python3 -m pytest ../../tests/ -v --tb=short
```

Tests use an in-memory SQLite database (`StaticPool`) and set `TESTING=1` to disable rate limiting.

### Test structure

- `tests/unit/` — one service or rule at a time
- `tests/integration/` — purchase, refund and catalog flows, regressions, and concurrency
- `tests/security/` — authentication and tenant isolation

`test_concurrency.py` uses SQLite unless `CONCURRENCY_DATABASE_URL` names an empty PostgreSQL database.

### Adding tests

- Place in the appropriate subdirectory
- Use `client` and `session` fixtures from `tests/conftest.py`
- Use `demo_merchant`, `demo_buyer`, `buyer_headers` fixtures for authenticated flows
- Password for test accounts: `TestPass123!` (meets Phase 12 validation rules)

---

## Database

### Development (SQLite)

Default. No setup needed. Database file: `agentsetu.db`.

Reset: delete the file and restart.

### Staging/Production (PostgreSQL)

```env
DATABASE_URL=postgresql://user:pass@host:5432/agentsetu
```

Schema changes: use Alembic.

```bash
# Generate migration after model changes
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Check current version
alembic current
```

---

## Key Conventions

### Error format

All API errors return:
```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable message",
    "request_id": "req_abc123",
    "details": {}
  }
}
```

Error codes are defined in `errors.py::ErrorCode`.

### Auth

- JWT in `Authorization: Bearer <token>` header
- `get_current_user` dependency raises 401 if missing
- `get_optional_user` returns `None` for anonymous endpoints
- Identity is **always** from the JWT, never from request body

### Audit

Every material action calls `audit_service.record()` with:
- `transaction_id`, `correlation_id` — for grouping
- `actor` — who did it (user_id or "agentsetu" or "razorpay")
- `event_type` — what happened (e.g., `policy.decision`, `payment.created`)
- `decision`, `reason_codes` — why

---

## Environment Variables

See `services/api/.env.example` for all available settings.

Key ones for development:
- `APP_MODE=demo` — seeds sample merchants (tables and `/docs` are automatic outside production)
- `FRONTEND_URL` — where buyers return after paying
- `DATABASE_URL=sqlite:///./agentsetu.db`
- `SECRET_KEY` — can stay empty in demo mode only (a public, insecure key is used)
- `LOG_FORMAT=text` — human-readable logs
