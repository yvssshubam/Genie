"""Finds a restaurant by the name a person typed. Code does this, never the AI."""

import re

from app.policy.ranking import Restaurant


def squeeze(name: str) -> str:
    return "".join(name.casefold().split())


def find_by_name(asked: str, restaurants: list[Restaurant]) -> Restaurant | None:
    """The restaurant with exactly this name, ignoring capital letters and spaces."""
    for restaurant in restaurants:
        if squeeze(restaurant.name) == squeeze(asked):
            return restaurant
    return None


def last_number(name: str) -> int | None:
    numbers = re.findall(r"[0-9]+", name)
    return int(numbers[-1][:9]) if numbers else None


def did_you_mean(asked: str, restaurants: list[Restaurant], limit: int = 3) -> list[Restaurant]:
    """Every name in the data ends with its own number, so the same number is the best clue.

    If no number matches, the names that share the most words.
    """
    number = last_number(asked)
    same_number = [one for one in restaurants if number and last_number(one.name) == number]
    if same_number:
        return same_number[:limit]

    asked_words = set(asked.casefold().split())

    def shared_words(restaurant: Restaurant) -> int:
        return len(asked_words & set(restaurant.name.casefold().split()))

    similar = [restaurant for restaurant in restaurants if shared_words(restaurant)]
    return sorted(similar, key=lambda one: (-shared_words(one), one.id))[:limit]
