"""How many of a dish does a message say? Our code reads this, never the AI. No database here."""

import pytest

from app.policy.hindi_names import HINDI_NAMES
from app.policy.how_many import adds_to_it, counts_for, counts_in, still_counting
from tests.test_dish_names import MASALA, MENU, MYSORE, RAVA

POLITE = (
    "kar de bhej mangwa laga hata dikha bana la dila khila pack rakh bhijwa karwa dilwa".split()
)
IN_HINDI = ["कर दो", "दे दो", "भेज दो", "मंगवा दो", "लगा दो", "हटा दो", "दिखा दो", "ऐड कर दो"]


def said(text: str, name: str = "Masala Dosa") -> list[int]:
    return [one.number for one in counts_for(counts_in(text, MENU), name)]


@pytest.mark.parametrize("name", HINDI_NAMES)
def test_every_dish_with_and_without_a_number(name):
    for polite in ("order kar do", "bhej do", "do", "add kar do please", "order kar 2"):
        assert said(f"{name} {polite}", name) == []
    for two in ("do {}", "do {} order kar do", "do plate {} bhej do", "2 {}", "two {}s please"):
        assert said(two.format(name), name) == [2]
    assert said(f"{HINDI_NAMES[name]} ऑर्डर कर दो", name) == []
    assert said(f"दो {HINDI_NAMES[name]} ऑर्डर कर दो", name) == [2]


@pytest.mark.parametrize("verb", POLITE)
def test_do_behind_a_verb_is_never_a_number(verb):
    for text in ("masala dosa {} do", "{} do masala dosa", "masala dosa {} do na", "{} do"):
        assert said(text.format(verb)) == []
    assert said(f"do masala dosa {verb} do") == [2]


@pytest.mark.parametrize("words", IN_HINDI)
def test_the_same_in_hindi_letters(words):
    assert said(f"मसाला डोसा {words}") == [] and said(f"दो मसाला डोसा {words}") == [2]


@pytest.mark.parametrize(
    "text",
    [
        "masala dosa",
        "masala dosa kardo",
        "masala dosa do mere liye",
        "masala dosa do cart mein",
        "masala dosa do Dosa Junction 7 se",
        "masala dosa do 200 ke andar",
        "masala dosa order kar do do sau ke andar",
        "masala dosa order kar do, do sau tak",
        "masala dosa Chaat Hub 1 se order kar do",
        "masala dosa bees minute mein bhej do",
        "masala dosa, spice 2",
        "masala dosa do log ke liye",
        "masala dosa for two people",
        "masala dosa for the two of us",
        "masala dosa rated above 4.5",
        "option 2, masala dosa",
        "doosra wala",
        "the second one",
        "do you have masala dosa?",
        "please do send it",
        "add both",
        "dono de do",
        "masala dosa aur do idli sambar",
        "idli sambar 2 aur masala dosa",
    ],
)
def test_no_number_for_the_dosa(text):
    assert said(text) == []


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("masala dosa do plate", [2]),
        ("masala dosa do do", [2]),
        ("masala dosa do kar do", [2]),
        ("do teekhe wale masala dosa", [2]),
        ("mujhe do masala dosa do", [2]),
        ("order do masala dosa", [2]),
        ("masala dosa x 3", [3]),
        ("masala dosa 3", [3]),
        ("3x masala dosa", [3]),
        ("ek masala dosa", [1]),
        ("a masala dosa", [1]),
        ("a couple of masala dosas", [2]),
        ("das masala dosa bhej do", [10]),
        ("twelve masala dosas", [12]),
        ("do masala dosa aur teen idli sambar", [2]),
        ("the first one, make it 3, no wait, 2", [3, 2]),
        ("pehla wala do kar do", [2]),
        ("two of the first one", [2]),
        ("do plate Chaat Hub 1 se", [2]),
        ("do dosa", [2]),  # any dosa
    ],
)
def test_numbers_for_the_dosa(text, numbers):
    assert said(text) == numbers


SHOWN = [MASALA, RAVA, MYSORE]


@pytest.mark.parametrize(
    ("before", "now", "numbers"),
    [
        ("do dosa bhej do", "pehla wala", [2]),
        ("do dosa bhej do", "masala dosa", [2]),  # their choice from the list
        ("do dosa bhej do", "under 300", [2]),
        ("do dosa bhej do", "ek masala dosa", []),  # the new number counts, see below
        ("do masala dosa bhej do", "masala dosa order kar do", []),
        ("do dosa aur teen idli sambar", "pehla wala", [2]),
        ("do snack bhej do", "the masala dosa", [2]),
        ("do snack bhej do", "biryani dikhao", []),
    ],
)
def test_a_number_from_before(before, now, numbers):
    earlier, new = counts_in(before, MENU), counts_in(now, MENU)
    kept = still_counting(earlier, now, new, MENU, SHOWN)
    assert [one.number for one in counts_for(kept, "Masala Dosa")] == numbers


def test_one_more_of_it():
    for text in ("ek aur dosa", "another dosa", "dosa bhi", "add masala dosa", "one more"):
        assert adds_to_it(text)
    for text in ("masala dosa order kar do", "masala dosa chahiye", "masala dosa please"):
        assert not adds_to_it(text)
