"""The Hinglish sentences: each one keeps the facts of the English one, and none is missing."""

import re

import pytest

from app.genie import guard, my_order, stream, turn, words
from app.genie.allergy_question import TAP_A_BUTTON, words_for_this_chat
from app.genie.lines import STATUS_IN_WORDS, WORKING, done_line
from app.genie.waiter import ASK_ELSEWHERE
from app.policy import scope
from app.policy.approval import REASON_IN_WORDS
from app.policy.emergency import EMERGENCY
from app.policy.in_hinglish import BLANK, SENTENCES, STATUS, say_in, still_english
from app.policy.picks import ALL_SEEN, ONLY_DESSERTS, more_note
from app.policy.reply_rules import NO_PROMISES, ONLY_MENU_PRICES
from app.policy.safety import ALLERGEN_NOTE
from app.services.no_match import OTHER_CAUSES
from app.services.order_answers import ASK_ADDRESS
from app.services.search import CLOSED, SOLD_OUT

DISH = {
    "name": "Kadai Paneer (Regular)",
    "price": 272,
    "veg_type": "egg",
    "spice_level": 4,
    "eta_minutes": 28,
    "rating": 4.5,
    "labels": [],
    "restaurant": {"name": "Tadka Cafe 73", "cuisine": "North Indian", "rating": 4.0},
}


def test_each_sentence_keeps_its_blanks():
    for english, hinglish in SENTENCES.items():
        assert set(BLANK.findall(english)) == set(BLANK.findall(hinglish)), english
        # A number, a rupee sign or a question mark must not get lost.
        for sign in ("₹", "112", "1:30 PM"):
            assert (sign in english) == (sign in hinglish), english
        assert english.endswith("?") == hinglish.endswith("?"), english


def test_english_is_never_changed():
    for english in SENTENCES:
        assert say_in("english", english) == english


FIXED = [
    *(EMERGENCY, scope.ONLY_FOOD, scope.FOOD_ONLY, guard.TOO_LONG, guard.PLAIN_WORDS),
    *(guard.FOOD_PART, stream.USED_UP, stream.BUSY, stream.NO_KEY, stream.FAILED),
    *(stream.FAILED_AGAIN, turn.TAP_TO_ORDER, my_order.NO_ORDER, my_order.WHICH_ORDER),
    *(words.WHICH_ONE, ASK_ELSEWHERE, words.SET_JAIN, words.WHAT_DOES_DO_MEAN, words.NOT_ORDERED),
    *(words.ONLY_THESE_SEVEN, words.which_allergy(""), words.which_allergy("xyz"), TAP_A_BUTTON),
    *(NO_PROMISES, ONLY_MENU_PRICES, ALLERGEN_NOTE, ALL_SEEN, ONLY_DESSERTS, ASK_ADDRESS),
    *(CLOSED.message, SOLD_OUT.message, words.RIGHT_SPICE, words.FAST, words.EXACT_PRICE),
    *words.NOT_ON_THE_MENU.values(),
    *REASON_IN_WORDS.values(),
    *OTHER_CAUSES.values(),
    *WORKING.values(),
    *(more_note(number, thing) for number in (1, 4) for thing in ("restaurant", "version")),
    *(words.still_left_out(["peanut", "egg"], *where) for where in ((1, 1), (1, 0), (0, 1))),
    *(words_for_this_chat(["egg"], only) for only in ([], ["egg"])),
    *(words.kind_question(["Mild", "Sweet"], limits) for limits in (True, False)),
    *(words.swap_heading("Kadai Paneer", "Dosa Co", than) for than in ([], ["cheaper"])),
    *(words.nothing_instead(than, limits) for than in ([], ["spicier"]) for limits in (0, 1)),
    *(words.low_rating_words([DISH], only) for only in (True, False)),
    *(f"Your order from Dosa Co is {status}." for status in STATUS_IN_WORDS.values()),
    done_line("add_to_cart", {"item_count": 1, "total": 343}),
    done_line("search_restaurants", {"picks": [1, 2, 3]}),
    done_line("search_restaurants", {"picks": []}),
    done_line("cancel_order", {}),
]


@pytest.mark.parametrize("text", FIXED)
def test_no_sentence_is_missing(text):
    assert still_english(text) == []
    # The page makes links of these words.
    for link in ("My food rules", "cart page", "Your orders"):
        assert (link in text) == (link in say_in("hinglish", text))


def test_every_order_status_has_words():
    assert set(STATUS) == set(STATUS_IN_WORDS.values())


def test_a_refusal_keeps_its_reason():
    def refused(*facts):
        text = words.refusal("Peanut Chikki", [{"fact": fact} for fact in facts])
        assert still_english(text) == []
        return say_in("hinglish", text)

    end = "isliye yeh aapko nahi de sakte."
    assert refused("has peanut") == f"Peanut Chikki mein peanut hai, {end}"
    assert (
        refused("has peanut", "has tree nut")
        == f"Peanut Chikki mein peanut aur tree nut hai, {end}"
    )
    assert refused("isn't vegetarian") == f"Peanut Chikki vegetarian nahi hai, {end}"
    both = refused("isn't Jain-friendly", "has egg")
    assert both == f"Peanut Chikki Jain-friendly nahi hai aur usmein egg hai, {end}"
    assert refused("has no allergen list") == f"Peanut Chikki ki allergen list nahi hai, {end}"


def test_only_the_reason_of_a_dish_line_changes():
    """The page reads the facts of the line."""
    line = words.dish_line(1, DISH, "₹28 under your limit.")
    facts = line.removesuffix("₹28 under your limit.")
    assert say_in("hinglish", line) == f"{facts}Aapki limit se ₹28 kam."


def test_names_and_numbers_stay():
    text = "Your budget for this chat is ₹1,350.50 now. The total went up from ₹343 to ₹686."
    hinglish = say_in("hinglish", text)
    assert re.findall(r"₹[\d,.]*\d", hinglish) == ["₹1,350.50", "₹343", "₹686"]
    asked = say_in("hinglish", "There is no And Or Dosa in your cart.")
    assert asked == "Aapke cart mein And Or Dosa nahi hai."


def test_unknown_words_stay_as_they_are():
    """Such as the words of the AI, which are in Hinglish already."""
    text = "Bilkul! Yeh lijiye.\n\nKuch aur chahiye?"
    assert say_in("hinglish", text) == text
