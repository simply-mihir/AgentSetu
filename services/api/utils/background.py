"""Small jobs that run beside the API, in every worker. Each has to be safe to run twice at once."""
import logging
import threading
import time
from collections.abc import Callable

from config import settings

logger = logging.getLogger(__name__)

_last_used = time.monotonic()


def used() -> None:
    """Someone uses the API, so the jobs have to run."""
    global _last_used
    _last_used = time.monotonic()


def _paused() -> bool:
    """Free databases count the time they are awake, and every query wakes them."""
    limit = settings.jobs_idle_minutes * 60
    return limit > 0 and time.monotonic() - _last_used > limit


def repeat(name: str, job: Callable[[int], object], *, minutes: float, first_wait: float, even_if_idle: bool = False) -> threading.Event:
    """Run `job(run_number)` every few minutes until the returned event is set."""
    stop = threading.Event()

    def loop() -> None:
        run, wait = 0, first_wait
        while not stop.wait(wait):
            wait = minutes * 60
            if _paused() and not even_if_idle:
                continue
            try:
                job(run)
            except Exception:  # one bad run must not end the job
                logger.exception("%s failed", name)
            run += 1

    threading.Thread(target=loop, name=name, daemon=True).start()
    return stop
