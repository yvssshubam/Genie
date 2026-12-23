"""Makes text from the dataset safe to pass on. Restaurants wrote it, so we don't trust it.

A description is never passed on at all. This only covers names, cuisines and opening hours.
"""

import re
import unicodedata

CUISINES = [
    "Biryani",
    "Chinese",
    "Desserts",
    "Healthy",
    "North Indian",
    "Seafood",
    "South Indian",
    "Street Food",
]
MAX_NAME_LENGTH = 60
MARKUP = set("<>{}[]`*#|\\")
HOURS = re.compile(r"\d\d:\d\d-\d\d:\d\d")


def clean_name(text: str) -> str:
    """One short line, without invisible characters or markup."""
    one_line = " ".join(text.split())
    kept = [
        letter
        for letter in one_line
        # Unicode's "C" groups are control characters and invisible ones.
        if letter not in MARKUP and not unicodedata.category(letter).startswith("C")
    ]
    return "".join(kept)[:MAX_NAME_LENGTH].strip()


def clean_cuisine(text: str) -> str:
    return text if text in CUISINES else "Other"


def clean_hours(text: str) -> str | None:
    return text if HOURS.fullmatch(text) else None
