"""The chat page shows Genie's dishes as cards. It reads them from the lines that dish_line()
writes, so both must have the same form."""

import re
from pathlib import Path

import pytest

from app.genie.words import RIGHT_SPICE, dish_line

SCRIPT = Path(__file__).parent.parent / "web" / "src" / "chat" / "answerLines.js"


def read_card(line: str) -> tuple | None:
    """Uses the pattern of the page itself. It has only signs that Python reads the same way."""
    pattern = re.search(r"^const DISH_LINE =\s*/(.+)/$", SCRIPT.read_text("utf-8"), re.MULTILINE)
    found = re.fullmatch(pattern[1].removeprefix("^").removesuffix("$"), line)
    return found.groups() if found else None


def dish(name="Kadai Paneer (Regular)", veg_type="veg", place="Tadka Cafe 73") -> dict:
    return {
        "name": name,
        "price": 272,
        "veg_type": veg_type,
        "spice_level": 4,
        "eta_minutes": 28,
        "rating": 4.5,
        "restaurant": {"name": place, "cuisine": "North Indian", "rating": 4.0},
    }


@pytest.mark.parametrize("reason", ["", RIGHT_SPICE, "₹28 under your limit."])
def test_the_page_reads_the_dish_line(reason):
    card = read_card(dish_line(2, dish(), reason))
    place = ("Tadka Cafe 73", "North Indian", "4.0")
    assert card == (
        "2",
        "Kadai Paneer (Regular)",
        "272",
        "4",
        "28",
        None,
        *place,
        "4.5",
        reason or None,
    )


def test_egg_and_strange_names():
    card = read_card(dish_line(1, dish("Rice, ₹1. Spice 0", "egg", "Eat, a lot. From home"), ""))
    assert card[1] == "Rice, ₹1. Spice 0"
    assert card[5] == "Contains egg. "
    assert card[6] == "Eat, a lot. From home"


def test_other_text_is_no_card():
    assert read_card("Which one would you like?") is None
    assert read_card("1. Masala Dosa, ₹272.") is None
