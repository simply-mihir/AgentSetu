"""
One shared rate limiter. Disabled under TESTING so tests don't exhaust it.

With REDIS_URL set, all server processes count together. Without it, or while
Redis is unreachable, each process counts on its own in memory, so limits are
looser but never switched off.
"""
import logging
import os

from slowapi import Limiter
from slowapi.util import get_remote_address

from config import settings

logger = logging.getLogger(__name__)

_testing = os.environ.get("TESTING", "").lower() in ("1", "true")


def make_limiter(redis_url: str, enabled: bool = True) -> Limiter:
    if redis_url:
        try:
            return Limiter(
                key_func=get_remote_address, enabled=enabled, key_prefix="agentsetu", storage_uri=redis_url,
                # Seconds. A request waits for this at most, and only while Redis is not known to be down.
                storage_options={"socket_connect_timeout": 2, "socket_timeout": 2},  # type: ignore[dict-item]
                in_memory_fallback_enabled=True,
            )
        except Exception as e:  # an address that is not a Redis URL; its text may hold a password
            logger.error("REDIS_URL is not usable (%s). Rate limits are counted per process", type(e).__name__)
    return Limiter(key_func=get_remote_address, enabled=enabled)


limiter = make_limiter(settings.redis_url, enabled=not _testing)
