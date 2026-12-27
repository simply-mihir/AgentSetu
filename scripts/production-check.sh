#!/usr/bin/env bash
# ──────────────────────────────────────────────────────────────────────────────
# AgentSetu Production Readiness Check
# Run before any production deployment to catch misconfigurations.
# Usage: ./scripts/production-check.sh [BASE_URL]
# ──────────────────────────────────────────────────────────────────────────────
set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"
PASS=0
FAIL=0
WARN=0

check() {
    local label="$1"
    local result="$2"  # 0 = pass, 1 = fail, 2 = warn
    if [ "$result" -eq 0 ]; then
        echo "  ✅ $label"
        PASS=$((PASS + 1))
    elif [ "$result" -eq 2 ]; then
        echo "  ⚠️  $label"
        WARN=$((WARN + 1))
    else
        echo "  ❌ $label"
        FAIL=$((FAIL + 1))
    fi
}

# Runs a command and records whether it succeeded. Under `set -e`, a bare
# `grep …; check "…" $?` would end the script at the first failure.
check_cmd() {
    local label="$1"; shift
    if "$@" >/dev/null 2>&1; then check "$label" 0; else check "$label" 1; fi
}
has_header() { grep -qi "$1" <<< "$HEADERS"; }

echo "╔══════════════════════════════════════════════════════════════╗"
echo "║  AgentSetu Production Readiness Check                      ║"
echo "║  Target: $BASE_URL"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""

# ── 1. Health endpoints ──────────────────────────────────────────────────────
echo "── Health Checks ──"
HEALTH=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/health" 2>/dev/null || true)
if [ "$HEALTH" = "000" ]; then
    echo "  ❌ Cannot reach $BASE_URL"
    exit 1
fi
check "GET /health returns 200" "$([ "$HEALTH" = "200" ] && echo 0 || echo 1)"

READY=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/ready" 2>/dev/null || true)
check "GET /ready returns 200" "$([ "$READY" = "200" ] && echo 0 || echo 1)"

# ── 2. Security headers ─────────────────────────────────────────────────────
echo ""
echo "── Security Headers ──"
HEADERS=$(curl -s -D - -o /dev/null "$BASE_URL/health" 2>/dev/null || true)

check_cmd "X-Content-Type-Options: nosniff" has_header "x-content-type-options: nosniff"

check_cmd "X-Frame-Options: DENY" has_header "x-frame-options: deny"

check_cmd "Referrer-Policy present" has_header "referrer-policy"

check_cmd "X-Request-ID present" has_header "x-request-id"

check_cmd "Cache-Control: no-store" has_header "cache-control: no-store"

# ── 3. Error format ─────────────────────────────────────────────────────────
echo ""
echo "── Error Format ──"
ERR_BODY=$(curl -s "$BASE_URL/v1/transactions/" 2>/dev/null || true)
check_cmd "401 returns standard error envelope" \
    python3 -c "import sys,json; assert json.loads(sys.argv[1])['error']['code']" "$ERR_BODY"

# ── 4. Docs disabled in production ───────────────────────────────────────────
echo ""
echo "── Production Config ──"
DOCS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/docs" 2>/dev/null || true)
if [ "$DOCS" = "404" ]; then
    check "/docs disabled (production)" 0
else
    check "/docs still accessible (should be disabled in production)" 2
fi

# Simulated payments accept any "payment", so they must be off
PAYMENTS=$(curl -s "$BASE_URL/health" 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('payments',''))" 2>/dev/null || true)
check "Real Razorpay payments (not simulated)" "$([ "$PAYMENTS" = "razorpay" ] && echo 0 || echo 1)"

# ── 5. CORS check ───────────────────────────────────────────────────────────
CORS_HEADER=$(curl -s -H "Origin: http://evil.com" -D - -o /dev/null "$BASE_URL/health" 2>/dev/null | grep -i "access-control-allow-origin" || true)
if echo "$CORS_HEADER" | grep -q "evil.com"; then
    check "CORS does NOT allow arbitrary origins" 1
elif echo "$CORS_HEADER" | grep -q "\*"; then
    check "CORS wildcard (ok for dev, NOT for production)" 2
else
    check "CORS restricted to configured origins" 0
fi

# ── Summary ──────────────────────────────────────────────────────────────────
echo ""
echo "════════════════════════════════════════════════════════════════"
echo "  Results: $PASS passed, $FAIL failed, $WARN warnings"
if [ "$FAIL" -gt 0 ]; then
    echo "  ❌ NOT READY FOR PRODUCTION"
    exit 1
elif [ "$WARN" -gt 0 ]; then
    echo "  ⚠️  REVIEW WARNINGS BEFORE PRODUCTION"
    exit 0
else
    echo "  ✅ PRODUCTION READY"
    exit 0
fi
