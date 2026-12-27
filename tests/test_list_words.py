"""Which dish of the list does a message name? Without a database and without an AI."""

import pytest

from app.policy.dish_names import MenuNames, Shown
from app.policy.hindi_names import HINDI_NAMES
from app.policy.list_words import named_on_list, normal_one

MENU = MenuNames(
    tuple(HINDI_NAMES), ("Dosa Junction 7", "Chaat Hub 1", "Masala House 3", "Biryani Co 4")
)


def dish(dish_id, name, place="Chaat Hub 1", price=148) -> Shown:
    return Shown(dish_id, name, place, price, 2)


VADA = dish("A", "Medu Vada", price=120)
MASALA = dish("B", "Masala Dosa", "Dosa Junction 7")
MYSORE = dish("C", "Mysore Masala Dosa (Large)", price=180)
TIKKA = dish("D", "Paneer Tikka Salad")
LIST = [VADA, MASALA, MYSORE]


def names(text, shown=LIST):
    return named_on_list(text, shown, MENU)


@pytest.mark.parametrize("name", HINDI_NAMES)
@pytest.mark.parametrize("words", ["{}", "{} kar do", "I'll take the {} please", "{} order karo"])
def test_every_dish_in_english_and_in_hindi_letters(name, words):
    other = MASALA if name != "Masala Dosa" else VADA
    for said in (name, HINDI_NAMES[name]):
        found = names(words.format(said), [other, dish("X", f"{name} (Regular)", "Biryani Co 4")])
        assert found and found.ids == ("X",) and found.is_plain and not found.is_open


def test_an_exact_name_wins():
    assert names("masala dosa kar do").ids == ("B",)
    assert names("mysore masala dosa kar do").ids == names("the mysore one").ids == ("C",)


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("masala dosa kar do", "Mysore Masala Dosa (Large)"),
        ("मसाला डोसा कर दो", "Mysore Masala Dosa (Large)"),
        ("biryani please", "Hyderabadi Chicken Biryani"),
        ("chicken biryani mangwa do", "Hyderabadi Chicken Biryani (Combo)"),
        ("बिरयानी कर दो", "Veg Dum Biryani"),
        ("fried rice kar do", "Schezwan Fried Rice"),
        ("paneer kar do", "Kadai Paneer"),
        ("I'll take the noodles", "Veg Hakka Noodles"),
        ("chaat bhej do", "Sprouts Chaat"),
    ],
)
def test_a_short_name_fits_one_dish(said, name):
    found = names(said, [VADA, dish("X", name)])
    assert found and found.ids == ("X",) and found.is_plain and not found.is_open


def test_every_word_has_to_be_in_the_name():
    assert names("paneer dosa kar do", [VADA, MYSORE]) is None
    assert names("rava dosa kar do", [VADA, MYSORE]) is None
    assert names("veg masala dosa", [VADA, MYSORE]) is None
    assert names("mutton biryani", [VADA, dish("X", "Hyderabadi Chicken Biryani")]) is None


def test_a_short_name_fits_two():
    two = [MYSORE, VADA, dish("E", "Mysore Masala Dosa", "Masala House 3", 99)]
    found = names("masala dosa kar do", two)
    assert found.ids == ("C", "E") and found.is_open and found.is_plain
    assert names("masala dosa from masala house 3", two).ids == ("E",)


NORMAL = [
    "normal masala dosa",
    "plain masala dosa kar do",
    "sada masala dosa",
    "saada masala dosa mangwa do",
    "सादा मसाला डोसा",
    "नॉर्मल मसाला डोसा कर दो",
]


@pytest.mark.parametrize("text", NORMAL)
def test_the_normal_one_is_not_the_mysore_one(text):
    assert names(text, [VADA, MYSORE]) is None
    # With a Masala Dosa on the list, the AI is told that this is the one they name.
    assert names(text).ids == ("B",)


@pytest.mark.parametrize("shown", [LIST, [VADA, MYSORE]])
@pytest.mark.parametrize(
    "text",
    [
        "masala dosa, not the mysore one",
        "masala dosa, mysore wala nahi",
        "मसाला डोसा, मैसूर वाला नहीं",
        "masala dosa from biryani co 4",
        "show me other masala dosas",
    ],
)
def test_they_say_that_they_want_another_one(text, shown):
    assert names(text, shown) is None


def test_two_fit():
    found = names("dosa kar do")
    assert found.ids == ("B", "C") and found.is_open and found.is_plain
    same = [MASALA, VADA, dish("E", "Masala Dosa", "Masala House 3", 99)]
    assert names("masala dosa", same).ids == ("B", "E")
    assert names("masala dosa from masala house 3", same).ids == ("E",)
    assert names("the masala dosa for ₹99", same).ids == ("E",)


def test_other_words_too():
    """The AI reads these, and is told which dish was named."""
    for text in (
        "masala dosa final karte hain",
        "masala dosa and a coke",
        "masala dosa, extra hot",
    ):
        assert names(text).ids == ("B",) and not names(text).is_plain
    assert names("masala dosa and the medu vada").ids == ("A", "B")


def test_no_and_then_a_dish():
    assert names("no, masala dosa kar do").ids == ("B",)
    assert names("nahi, the medu vada").ids == ("A",)
    assert names("no masala dosa") is None


def test_veg_alone_is_a_diet():
    """ "Only veg" is a wish. "The paneer one", and also "paneer" alone, is on the list."""
    shown = [VADA, TIKKA, dish("V", "Veg Manchurian")]
    assert names("only veg please", shown) is None
    assert names("something with paneer", shown) is None
    assert names("mujhe paneer chahiye", shown).ids == ("D",)
    assert names("paneer wala kar do", shown).ids == names("the paneer one", shown).ids == ("D",)


@pytest.mark.parametrize(
    "text",
    [
        "the second one",
        "yes",
        "kar do",
        "biryani",
        "masala dosa?",
        "do you have masala dosa",
        "is the masala dosa spicy",
        "masala dosa kaisa hai",
        "what about masala dosa",
        "show me masala dosa",
        "masala dosa dikhao",
        "मसाला डोसा दिखाओ",
        "other masala dosas",
        "another masala dosa",
        "one more masala dosa",
        "kisi aur restaurant ka masala dosa",
        "masala dosa kahin aur se",
        "masala dosa from biryani co 4",
        "masala dosa in Chennai",
        "masala dosa under 200",
        "masala dosa 200 ke andar",
        "masala dosa for ₹250",
        "masala dosa in 20 minutes",
        "a cheaper masala dosa",
        "large masala dosa",
        "without masala dosa",
        "masala dosa nahi",
        "masala dosa hata do",
        "remove the masala dosa",
        "swap the vada for a masala dosa",
        "something like masala dosa but different",
    ],
)
def test_no_choice(text):
    assert names(text) is None


def test_no_list():
    assert names("masala dosa kar do", []) is None


@pytest.mark.parametrize(
    "text",
    [
        "no, the normal one",
        "no the normal one please",
        "I want the plain one instead",
        "not the mysore one",
        "no, masala dosa",
        "nahi normal wala",
        "mysore wala nahi, masala dosa",
        "नहीं, प्लेन वाला",
    ],
)
def test_after_a_total_the_normal_one(text):
    assert normal_one(text, "Mysore Masala Dosa (Large)", MENU) == "Masala Dosa"
    assert normal_one(text, "Kadai Paneer", MENU) is None  # no other dish is inside this name


@pytest.mark.parametrize(
    "text",
    [
        "no",
        "yes",
        "the mysore one",
        "no, the gulab jamun",
        "normal gulab jamun",
        "a normal day, how are you?",
        "the normal one from chaat hub 1",
        "show me the normal ones",
        "masala dosa",
        "no, two of them",
    ],
)
def test_after_a_total_something_else(text):
    assert normal_one(text, "Mysore Masala Dosa (Large)", MENU) is None
