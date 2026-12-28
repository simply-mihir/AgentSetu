"""Limits for numbers that come from outside."""

MAX_NUMBER = 2**31 - 1        # the largest value of a PostgreSQL integer column
MAX_PRICE_INR = 10_000_000    # no product may cost more
MAX_DELIVERY_DAYS = 365


def clamp(value: int) -> int:
    """The nearest number the database can compare with."""
    return max(-MAX_NUMBER, min(value, MAX_NUMBER))
