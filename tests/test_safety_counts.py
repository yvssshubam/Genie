"""Checks the safety rules against a second, separate count made straight from the raw file.

The count below uses none of the app's rules on purpose. If both agree on every dish, a mistake
would have to be made twice, in two different ways.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.policy.safety import Eater, Status, check_dish

RAW = json.loads((Path(__file__).parent.parent / "data" / "dishes.json").read_text("utf-8"))
DIETS = ["veg", "eggetarian", "jain", "nonveg"]
ALLERGIES = [None, "peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish", "fish"]


def ids_from_raw_file(diet, allergy):
    ids = set()
    for dish in RAW:
        if diet == "veg" and dish["veg_type"] != "veg":
            continue
        if diet == "eggetarian" and dish["veg_type"] == "nonveg":
            continue
        if diet == "jain" and not (dish["veg_type"] == "veg" and dish["jain_friendly"]):
            continue
        if allergy in dish["allergens"]:
            continue
        if allergy == "fish" and "Fish" in dish["name"]:
            continue
        ids.add(dish["id"])
    return ids


def ids_from_our_rules(diet, allergy):
    person = Eater(diet=diet, allergens=[allergy] if allergy else [], other_allergies=[])
    verdicts = {dish["id"]: check_dish([person], [], SimpleNamespace(**dish)) for dish in RAW}
    # The dataset is complete, so a real dish is never UNKNOWN for these people.
    assert Status.UNKNOWN not in {verdict.status for verdict in verdicts.values()}
    return {dish_id for dish_id, verdict in verdicts.items() if verdict.status == Status.SAFE}


@pytest.mark.parametrize("allergy", ALLERGIES)
@pytest.mark.parametrize("diet", DIETS)
def test_same_safe_dishes_as_the_raw_file(diet, allergy):
    assert len(RAW) == 3000
    expected = ids_from_raw_file(diet, allergy)
    assert expected  # an empty answer on both sides would prove nothing
    assert ids_from_our_rules(diet, allergy) == expected
