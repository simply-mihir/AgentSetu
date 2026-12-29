"""
Free hosts stop a server that gets no requests for 15 minutes. This one calls its own
public address before that. The host only sees another visitor.

It cannot wake up by itself once it was stopped: .github/workflows/wake-demo.yml does that every morning.
"""
import logging
import threading
from datetime import datetime, timedelta, timezone

import httpx

from config import settings
from utils.background import repeat

logger = logging.getLogger(__name__)

EVERY_MINUTES = 10
INDIA = timezone(timedelta(hours=5, minutes=30))


def is_awake_time(now: datetime) -> bool:
    if not settings.awake_hours:
        return False
    start, end = map(int, settings.awake_hours.split("-"))
    return start <= now.astimezone(INDIA).hour < end


def call_self() -> None:
    if is_awake_time(datetime.now(timezone.utc)):
        httpx.get(f"{settings.base_url}/health", timeout=30).raise_for_status()


def start_keep_awake() -> threading.Event | None:
    if not settings.awake_hours:
        return None
    logger.info("Staying awake during these hours in India: %s", settings.awake_hours)
    return repeat("keep awake", lambda run: call_self(), minutes=EVERY_MINUTES, first_wait=EVERY_MINUTES * 60, even_if_idle=True)
