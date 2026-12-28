"""Links to uploaded pictures that keep working when the API moves to another address."""
import re

from sqlalchemy import String
from sqlalchemy.types import TypeDecorator

from config import settings

PATH = "/v1/images/"
_OWN = re.compile(rf"(?:https?://[^/\s]+)?({PATH}[0-9a-f]{{32}})")


class PictureLink(TypeDecorator):
    """Stores only the path of our own pictures and adds today's BASE_URL when reading. Other links stay as they are."""
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        own = value and _OWN.fullmatch(value)
        return own[1] if own else value

    def process_result_value(self, value, dialect):
        own = value and _OWN.fullmatch(value)
        return settings.base_url.rstrip("/") + own[1] if own else value
