"""The wishes that a chat remembers, as tags on the page: "Mild ✕" and "Under ₹300 ✕".

The list is fixed. A wish is added here only when the data has something to search on.
"""

from typing import Literal

from pydantic import BaseModel

from app.policy.picks import MILD

WishName = Literal["spice", "max_price", "max_eta_minutes", "min_rating", "cuisine", "prefer"]

# Each wish with its inputs of the search tool. Spice is one wish: a new one replaces both ends.
WISHES: dict[WishName, tuple[str, ...]] = {
    "spice": ("spice_min", "spice_max"),
    "max_price": ("max_price",),
    "max_eta_minutes": ("max_eta_minutes",),
    "min_rating": ("min_rating",),
    "cuisine": ("cuisine",),
    "prefer": ("prefer",),
}
WISH_FIELDS = tuple(field for fields in WISHES.values() for field in fields)


class WishTag(BaseModel):
    name: WishName
    label: str


def wish_tags(search: dict) -> list[WishTag]:
    """`search` holds the inputs of the last search. A dish or a restaurant gets no tag: it is
    only for that one search."""
    return [
        WishTag(name=name, label=label_of(name, search))
        for name, fields in WISHES.items()
        if any(field in search for field in fields)
    ]


def without_wish(search: dict, name: WishName) -> dict:
    return {field: value for field, value in search.items() if field not in WISHES[name]}


def label_of(name: WishName, search: dict) -> str:
    match name:
        case "spice":
            return spice_label(search.get("spice_min", 0), search.get("spice_max", 5))
        case "max_price":
            return f"Under ₹{search['max_price']}"
        case "max_eta_minutes":
            return f"Within {search['max_eta_minutes']} min"
        case "min_rating":
            return f"Rated {search['min_rating']:g} or more"
        case "cuisine":
            return search["cuisine"]
        case "prefer":
            return search["prefer"].capitalize()


def spice_label(lowest: int, highest: int) -> str:
    names = {(0, MILD): "Mild", (4, 5): "Spicy", (2, 3): "Mildly spicy"}
    if name := names.get((lowest, highest)):
        return name
    if lowest == highest:
        return f"Spice {lowest}"
    if lowest == 0:
        return f"Spice {highest} or less"
    return f"Spice {lowest} or more" if highest == 5 else f"Spice {lowest} to {highest}"
