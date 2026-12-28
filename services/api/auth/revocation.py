"""
N4 FIX: Token revocation store — Redis-backed with in-memory fallback.

Revoked JTIs are stored with a TTL matching the token's remaining lifetime,
so they auto-expire from Redis and never accumulate unboundedly.

In multi-process deployments (gunicorn workers, multiple pods), the Redis
store ensures a JTI revoked in one process is seen by all others.
"""
import logging
import time

logger = logging.getLogger(__name__)

# ── In-memory fallback ──────────────────────────────────────────────────────
_fallback_jtis: dict[str, float] = {}  # jti → time the token itself expires
_redis_client = None
_redis_retry_at = 0.0
_RETRY_SECONDS = 30  # after a failure, so an outage does not add a timeout to every request
_JTI_PREFIX = "agentsetu:jti:revoked:"
_USER_PREFIX = "agentsetu:user:revoked-before:"
_fallback_users: dict[str, int] = {}  # user_id → tokens issued before this time are refused


def _get_redis():
    """Lazy Redis connection — returns None if Redis is unavailable."""
    global _redis_client, _redis_retry_at
    if _redis_client is not None:
        return _redis_client
    if time.monotonic() < _redis_retry_at:
        return None

    from config import settings
    if not settings.redis_url:
        logger.debug("No REDIS_URL configured — using in-memory JTI revocation (not safe for multi-process)")
        return None

    try:
        import redis
        _redis_client = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=2,
        )
        # Test connection
        _redis_client.ping()
        logger.info("Redis JTI revocation store connected")
        return _redis_client
    except Exception as e:
        _redis_failed(e)
        return None


def _redis_failed(error: Exception) -> None:
    """Use memory for a while. Otherwise every request would wait for the same timeout."""
    global _redis_client, _redis_retry_at
    logger.warning(f"Redis unavailable for JTI revocation — using in-memory: {type(error).__name__}")
    _redis_client = None
    _redis_retry_at = time.monotonic() + _RETRY_SECONDS


def revoke_jti(jti: str, ttl_seconds: int = 86400) -> None:
    """
    Mark a JTI as revoked.

    Args:
        jti: The JWT ID to revoke.
        ttl_seconds: How long to keep the revocation (should match token's remaining TTL).
                     Defaults to 24 hours (the default token expiry).
    """
    # Always keep it in memory too, in case Redis becomes unavailable later.
    now = time.time()
    for expired in [j for j, expires in _fallback_jtis.items() if expires < now]:
        del _fallback_jtis[expired]
    _fallback_jtis[jti] = now + ttl_seconds
    r = _get_redis()
    if r:
        try:
            r.setex(f"{_JTI_PREFIX}{jti}", ttl_seconds, "1")
        except Exception as e:
            _redis_failed(e)


def revoke_user(user_id: str, ttl_seconds: int) -> None:
    """Refuse every token this user was issued before now. Their new tokens work."""
    now = int(time.time())
    _fallback_users[user_id] = now
    r = _get_redis()
    if r:
        try:
            r.setex(f"{_USER_PREFIX}{user_id}", ttl_seconds, now)
        except Exception as e:
            _redis_failed(e)


def is_revoked(jti: str, user_id: str = "", issued_at: int = 0) -> bool:
    """Check if a token was revoked, by itself or together with all of its user's tokens."""
    # Also check memory: the revocation may have happened during a Redis outage.
    if jti in _fallback_jtis or issued_at < _fallback_users.get(user_id, 0):
        return True
    r = _get_redis()
    if r:
        try:
            token, before = r.mget(f"{_JTI_PREFIX}{jti}", f"{_USER_PREFIX}{user_id}")
            return token is not None or issued_at < int(before or 0)
        except Exception as e:
            _redis_failed(e)
    return False
