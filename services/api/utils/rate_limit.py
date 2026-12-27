"""One shared rate limiter. Disabled under TESTING so tests don't exhaust it."""
import os

from slowapi import Limiter
from slowapi.util import get_remote_address

_testing = os.environ.get("TESTING", "").lower() in ("1", "true")

limiter = Limiter(key_func=get_remote_address, enabled=not _testing)
