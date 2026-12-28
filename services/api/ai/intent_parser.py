"""
Rule-based intent parsing.

Used when no LLM is configured or the LLM call fails, and to fill in explicit
numbers (budget, delivery) that the LLM missed. Pure functions, no I/O.
"""
import re

from utils.numbers import MAX_DELIVERY_DAYS, MAX_PRICE_INR

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
_AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k\b)?"
_BUDGET_PATTERNS = [
    re.compile(
        r"\b(?:under|below|less than|within|up ?to|at most|not more than|no more than|max(?:imum)?(?: of)?"
        r"|budget(?: is| of)?|cheaper than)\s*" + _AMOUNT, re.I),
    re.compile(r"(?:₹|\brs\.?|\binr)\s*(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", re.I),
    re.compile(r"\b(\d[\d,]*(?:\.\d+)?)\s*(k\b)?\s*(?:rupees|rs\b|inr\b|budget\b)", re.I),
]
_DELIVERY = re.compile(
    r"\b(?:deliver(?:y|ed)?\s+)?(?:in|within|under|by)?\s*(\d+|" + "|".join(_NUMBER_WORDS) + r")[\s-]*days?(?:\s+delivery)?\b",
    re.I,
)
_UNITS = r"kg|kgs|g|gm|gms|grams?|ml|l|ltr|litres?|liters?|w|watts?|mah|gb|tb|inch(?:es)?|days?|rupees|rs|inr|%|star"
_QUANTITY_PATTERNS = [
    re.compile(r"\b(\d+|" + "|".join(_NUMBER_WORDS) + r")\s*(?:x\b|packs?|packets?|pieces?|pcs|units?|bottles?|jars?|boxes)\b", re.I),
    re.compile(r"\bx\s*(\d+)\b", re.I),
    re.compile(
        r"\b(?:buy|get|need|order|want|purchase|find)(?:\s+me)?\s+(\d+|" + "|".join(_NUMBER_WORDS) + r")\b(?!\s*(?:" + _UNITS + r")\b)",
        re.I),
]
_QUALITY = {
    "organic", "premium", "fresh", "pure", "natural", "raw", "authentic", "best",
    "good", "quality", "cheap", "cheapest", "affordable", "fast", "fastest", "healthy", "original",
}
_STOPWORDS = set("""
a an and any are as at be buy buying can could deliver delivered delivery do find for from get give good have
help hey hi i i'd i'm if in is it item items like looking me my near need needs of on option options or order
pack packs packet packets piece pieces pcs please product products purchase rated s search shop show some
something stuff than thanks that the them there thing things this to today tomorrow top under unit units up
want wants we with within would you your bottle bottles jar jars box boxes budget rupees rs inr max maximum
minimum below less more most price priced rating ratings day days x
""".split())

MAX_QUANTITY = 100


def _to_int(text: str) -> int:
    return _NUMBER_WORDS.get(text.lower()) or int(text)


_MIN_STEM = 5  # shorter stems join unrelated words, such as 'corner' and 'corn'


def normalize_word(word: str) -> str:
    """Reduce a word to a stem, so 'spices' matches 'spice' and 'charger' matches 'charging'."""
    word = word.lower()
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    for ending in ("ing", "er", "ed", "e"):
        if word.endswith(ending) and len(word) - len(ending) >= _MIN_STEM:
            return word[:-len(ending)]
    return word


def tokenize(text: str) -> set[str]:
    return {normalize_word(w) for w in re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower())}


def content_words(text: str) -> list[str]:
    """Words that describe a product, in order, without filler or bare numbers."""
    words = []
    for word in re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower()):
        if word in _STOPWORDS or word in _NUMBER_WORDS or word.isdigit() or len(word) < 2:
            continue
        if word not in words:
            words.append(word)
    return words


def parse_intent_rules(message: str) -> dict:
    """Extract budget, delivery time, quantity and keywords from plain English."""
    text = message
    delivery = None
    match = _DELIVERY.search(text)
    if match:
        delivery = min(_to_int(match.group(1)), MAX_DELIVERY_DAYS)
        text = text[:match.start()] + " " + text[match.end():]  # so "within 2 days" is not a ₹2 budget
    elif re.search(r"\b(?:today|tomorrow|same[- ]day|next[- ]day)\b", text, re.I):
        delivery = 1

    budget = None
    for pattern in _BUDGET_PATTERNS:
        match = pattern.search(text)
        if match:
            amount = float(match.group(1).replace(",", "")) * (1000 if match.group(2) else 1)
            budget = int(min(amount, MAX_PRICE_INR))  # in this order: a long number becomes infinity
            text = text[:match.start()] + " " + text[match.end():]
            break

    quantity = 1
    for pattern in _QUANTITY_PATTERNS:
        match = pattern.search(text)
        if match:
            quantity = max(1, min(_to_int(match.group(1)), MAX_QUANTITY))
            text = text[:match.start(1)] + " " + text[match.end(1):]
            break

    words = content_words(text)
    return {
        "category": None,
        "max_budget_inr": budget or None,
        "delivery_sla_days": delivery or None,
        "quantity": quantity,
        "keywords": [w for w in words if w not in _QUALITY],
        "quality_preferences": [w for w in words if w in _QUALITY],
        "confidence": 0.6 if words else 0.2,
    }
