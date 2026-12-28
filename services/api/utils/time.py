"""
UTC time helpers.

Datetimes are stored as naive UTC for compatibility with the existing columns.
Models declare them as `NaiveDatetime`; SQLModel wants a timezone for a plain `datetime`.
Anything sent to a client must go through `iso_utc`, which adds the "Z" that
tells browsers the value is UTC and not local time.
"""
from datetime import datetime, timedelta, timezone

# Spending limits are in rupees, so the "day" they reset on is an Indian one.
IST = timezone(timedelta(hours=5, minutes=30))


def utc_now() -> datetime:
    """Current UTC time as a naive datetime (replaces datetime.utcnow())."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso_utc(value: datetime | None) -> str | None:
    """Serialize a naive UTC datetime as ISO 8601 with an explicit UTC marker."""
    return None if value is None else value.isoformat() + "Z"


def to_ist(value: datetime) -> datetime:
    """Convert a naive UTC datetime to Indian Standard Time."""
    return value.replace(tzinfo=timezone.utc).astimezone(IST)


def start_of_day_utc() -> datetime:
    """Start of the current Indian calendar day, as naive UTC."""
    midnight = to_ist(utc_now()).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc).replace(tzinfo=None)
