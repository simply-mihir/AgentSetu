"""Small jobs that run beside the API, in every worker. Each has to be safe to run twice at once."""
import logging
import threading
from collections.abc import Callable

logger = logging.getLogger(__name__)


def repeat(name: str, job: Callable[[int], object], *, minutes: float, first_wait: float) -> threading.Event:
    """Run `job(run_number)` every few minutes until the returned event is set."""
    stop = threading.Event()

    def loop() -> None:
        run, wait = 0, first_wait
        while not stop.wait(wait):
            try:
                job(run)
            except Exception:  # one bad run must not end the job
                logger.exception("%s failed", name)
            run += 1
            wait = minutes * 60

    threading.Thread(target=loop, name=name, daemon=True).start()
    return stop
