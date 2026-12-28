#!/bin/bash
# AgentSetu — Start all services

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"

# The chosen port, or the next free one if none was chosen. A chosen port that is taken is an error.
pick_port() {
  local name="$1" chosen="$2" port="$3" last
  port="${chosen:-$port}"; last=$((port + 20))
  while (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; do
    if [ -n "$chosen" ]; then
      echo "❌ Port $port is already in use. Choose another one, for example: $name=$((port + 10)) ./start.sh" >&2
      return 1
    fi
    port=$((port + 1))
    [ "$port" -lt "$last" ] || { echo "❌ No free port found. Set $name." >&2; return 1; }
  done
  echo "$port"
}
BACKEND_PORT="$(pick_port BACKEND_PORT "${BACKEND_PORT:-}" 8000)"
FRONTEND_PORT="$(pick_port FRONTEND_PORT "${FRONTEND_PORT:-}" 3001)"

echo ""
echo "⚡ AgentSetu — Starting Services"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# ── Backend ────────────────────────────────────────────────────────────────────
echo "🔧 Starting FastAPI backend (port $BACKEND_PORT)…"
cd "$ROOT/services/api"

# Use virtualenv if present, else system python
for venv in .venv venv; do
  if [ -f "$venv/bin/activate" ]; then
    source "$venv/bin/activate"
    break
  fi
done

# Install dependencies if one is missing or is not the version requirements.txt pins
if ! python3 - <<'PY'
import re, sys
from importlib.metadata import PackageNotFoundError, version

for line in open("requirements.txt"):
    match = re.match(r"([A-Za-z0-9._-]+)(?:\[[^]]*\])?==([^\s;#]+)", line)
    if not match:
        continue
    try:
        installed = version(match[1])
    except PackageNotFoundError:
        installed = None
    if installed != match[2]:
        print(f"  {match[1]}: {installed or 'not installed'}, needs {match[2]}")
        sys.exit(1)
PY
then
  echo "  Installing Python dependencies…"
  python3 -m pip install -r requirements.txt -q
fi

# Ensure .env exists
if [ ! -f ".env" ]; then
  echo "  ⚠️  No .env found — copying from .env.example"
  cp .env.example .env
  echo "  ✏️  Optional: add your Razorpay and OpenAI keys to services/api/.env"
fi

# Links to the web app (payment page, callback) and browser requests need this address
export FRONTEND_URL="${FRONTEND_URL:-http://localhost:$FRONTEND_PORT}"
export BASE_URL="${BASE_URL:-http://localhost:$BACKEND_PORT}"
export CORS_ORIGINS="${CORS_ORIGINS:-$FRONTEND_URL,http://localhost:3000}"

# Stop everything on exit, also when a step below fails
BACKEND_PID=""
FRONTEND_PID=""
cleanup() {
  trap - EXIT INT TERM
  echo ""
  echo "Stopping services…"
  # The frontend runs under npm, so stop its children too
  for pid in $BACKEND_PID $FRONTEND_PID; do
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT
trap 'exit 0' INT TERM

# Wait until a URL answers. Fails if the process dies or 60 seconds pass.
wait_for() {
  local url="$1" pid="$2" name="$3"
  for _ in $(seq 60); do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "  ❌ $name stopped while starting"
      return 1
    fi
    curl -sf -o /dev/null "$url" && return 0
    sleep 1
  done
  echo "  ❌ $name did not answer at $url"
  return 1
}

# Start backend
python3 -m uvicorn main:app --host 0.0.0.0 --port "$BACKEND_PORT" --reload &
BACKEND_PID=$!
echo "  ✓ Backend started (PID $BACKEND_PID)"
echo "  ✓ API:  http://localhost:$BACKEND_PORT"
echo "  ✓ Docs: http://localhost:$BACKEND_PORT/docs"
echo ""

wait_for "http://localhost:$BACKEND_PORT/ready" "$BACKEND_PID" "Backend"

# ── Frontend ───────────────────────────────────────────────────────────────────
echo "🎨 Starting Next.js frontend (port $FRONTEND_PORT)…"
cd "$ROOT/apps/web"

# Set API URL env var for frontend
export NEXT_PUBLIC_API_URL="http://localhost:$BACKEND_PORT"

# Install dependencies if there are none, or if the lock file changed since they were installed
if [ ! -f "node_modules/.package-lock.json" ] || [ "package-lock.json" -nt "node_modules/.package-lock.json" ]; then
  echo "  Installing Node.js dependencies…"
  npm ci --no-audit --no-fund --loglevel=error
fi

# Start frontend
LOG="$(mktemp -t agentsetu-next.XXXXXX)"
npm run dev -- -p "$FRONTEND_PORT" > "$LOG" 2>&1 &
FRONTEND_PID=$!
echo "  ✓ Frontend started (PID $FRONTEND_PID, log: $LOG)"
wait_for "http://localhost:$FRONTEND_PORT" "$FRONTEND_PID" "Frontend" || { tail -20 "$LOG"; exit 1; }

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🚀 AgentSetu is running!"
echo ""
echo "   🛒 Buyer:     http://localhost:$FRONTEND_PORT/buyer"
echo "   🏪 Merchant:  http://localhost:$FRONTEND_PORT/merchant"
echo "   📋 Audit:     http://localhost:$FRONTEND_PORT/audit"
echo "   📚 API Docs:  http://localhost:$BACKEND_PORT/docs"
echo ""
echo "   Demo merchants: OrganicKart · TechMart · SpiceWorld"
echo ""
echo "   Without API keys, payments are simulated and requests are parsed by built-in rules."
echo ""
echo "Press Ctrl+C to stop all services"
echo ""

wait
