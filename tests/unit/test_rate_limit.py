"""Rate limits are shared through Redis, and survive without it."""
import os

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from utils.rate_limit import make_limiter

REDIS_URL = os.environ.get("RATE_LIMIT_REDIS_URL", "")


def server(redis_url: str) -> TestClient:
    """One server process: its own app and its own limiter."""
    app, limiter = FastAPI(), make_limiter(redis_url)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.get("/limited")
    @limiter.limit("3/minute")
    def limited(request: Request):
        return {}

    return TestClient(app)


@pytest.mark.parametrize("url", [
    "",
    "redis://127.0.0.1:1/0",              # nothing listens there
    "https://not-a-redis.invalid",        # the wrong kind of address
])
def test_limits_still_apply_without_a_working_redis(url):
    client = server(url)
    assert [client.get("/limited").status_code for _ in range(5)] == [200, 200, 200, 429, 429]


@pytest.mark.skipif(not REDIS_URL, reason="needs RATE_LIMIT_REDIS_URL")
def test_processes_count_together():
    import redis
    redis.from_url(REDIS_URL).flushdb()
    first, second = server(REDIS_URL), server(REDIS_URL)
    codes = [client.get("/limited").status_code for client in (first, second, first, second, first)]
    assert codes == [200, 200, 200, 429, 429]
