"""Does a message name a dish? Our code reads this, never the AI. No database here."""

import pytest

from app.policy.dish_names import (
    MenuNames,
    Shown,
    dishes_meant,
    is_named,
    is_only_refused,
    other_place,
)
from app.policy.hindi_names import HINDI_NAMES

PLACES = ["Dosa Junction 7", "Dosa Junction 12", "Chaat Hub 1", "Masala House 3", "Biryani Co 4"]
MENU = MenuNames(tuple(HINDI_NAMES), tuple(PLACES))


def named(text: str) -> set[str]:
    return {name for name in MENU.dishes if is_named(text, name, MENU)}


@pytest.mark.parametrize("name", HINDI_NAMES)
def test_every_dish_by_its_name_in_english_and_in_hindi_letters(name):
    assert named(f"I want one {name}, please") == {name}
    assert named(f"एक {HINDI_NAMES[name]} चाहिए") == {name}
    assert named(f"ek {name.lower()} order kar do") == {name}


@pytest.mark.parametrize(
    ("text", "name"),
    [
        # Small typos
        ("masla dosa please", "Masala Dosa"),
        ("order a masala dosaa", "Masala Dosa"),
        ("chole bature", "Chole Bhature"),
        ("chhole bhatoore dena", "Chole Bhature"),
        ("gulaab jamoon", "Gulab Jamun"),
        ("two buter chicken", "Butter Chicken"),
        ("pav bhajji", "Pav Bhaji"),
        ("mysore masla dosa", "Mysore Masala Dosa"),
        # Written together, or apart
        ("panipuri", "Pani Puri"),
        ("vadapav dena", "Vada Pav"),
        ("ras malai", "Rasmalai"),
        # A part of the name that only one dish has
        ("chicken biryani for two", "Hyderabadi Chicken Biryani"),
        ("three idlis", "Idli Sambar"),
        ("an upma", "Rava Upma"),
        ("one veg thali (combo)", "Veg Thali"),
        ("a veg masala dosa", "Masala Dosa"),
        # Hinglish
        ("do masala dosa order karna hai", "Masala Dosa"),
        ("ek plate paani poori de do", "Pani Puri"),
        ("anda biryani mangwa do", "Egg Biryani"),
        # Hindi letters, as a speech service may write them
        ("मुझे दो मसाला दोसा चाहिए", "Masala Dosa"),
        ("एक छोले भटूरे ऑर्डर करो", "Chole Bhature"),
        ("वडा पाव देना", "Vada Pav"),
        ("गुलाब जामून", "Gulab Jamun"),
        # The restaurant's name is not the dish
        ("masala dosa from Dosa Junction 7", "Masala Dosa"),
        ("order gulab jamun from dosa junction", "Gulab Jamun"),
    ],
)
def test_a_dish_is_named(text, name):
    assert named(text) == {name}


def test_two_dishes_in_one_message():
    assert named("a masala dosa and two gulab jamuns") == {"Masala Dosa", "Gulab Jamun"}
    assert named("masala dosa gulab jamun dena") == {"Masala Dosa", "Gulab Jamun"}


@pytest.mark.parametrize(
    "text",
    [
        "order from Dosa Junction 7, whatever they recommend",
        "order from dosa juntion 7, whatever they recommend",
        "डोसा जंक्शन 7 से जो भी अच्छा हो मंगवा दो",
        "Masala House 3 se kuch bhi mangwa do",
        "the best biryani from Biryani Co 4",
        "you choose something for me",
        "something nice",
        "order something spicy under 300",
        "a dosa",  # there are two kinds
        "biryani please",
        "some chaat",
        "something with peanut",
        "paneer",
        "chocolate",
        "I chose the whole thing",
        "for my friend, better in a hurry",
        "non veg biryani",
        "not masala dosa",
        "anything without gulab jamun",
        "gulab jamun nahi, kuch aur",
        "paneer dosa",  # not on the menu
        "yes",
        "make it two",
        "",
    ],
)
def test_no_dish_is_named(text):
    assert named(text) == set()


# "Add dosa", after a list


def dish(dish_id, name, place="Chaat Hub 1", price=100, spice=2) -> Shown:
    return Shown(dish_id, name, place, price, spice)


RAVA = dish("A", "Rava Upma", price=120, spice=1)
MASALA = dish("B", "Masala Dosa", "Dosa Junction 7", 148, 2)
MYSORE = dish("C", "Mysore Masala Dosa", "Chaat Hub 1", 180, 4)


@pytest.mark.parametrize("text", ["add dosa", "add the dosa", "dosa add kar do", "डोसा डाल दो"])
def test_add_dosa(text):
    assert dishes_meant(text, [RAVA, MASALA], MENU).clear == {"B"}
    both = dishes_meant(text, [RAVA, MASALA, MYSORE], MENU)
    assert both.clear == set() and both.open == {"B", "C"}


@pytest.mark.parametrize("text", ["add that", "yes add it", "isko add kar do", "haan yeh wala"])
def test_add_that(text):
    assert dishes_meant(text, [MASALA], MENU).clear == {"B"}
    several = dishes_meant(text, [RAVA, MASALA], MENU)
    assert several.clear == set() and several.open == {"A", "B"}


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("the second one", "B"),
        ("doosra wala", "B"),
        ("the first and the third", "AC"),
        ("the last one", "C"),
        ("you choose", "A"),
        ("add all three", "ABC"),
        ("the masala dosa", "B"),  # its whole name
        ("the mysore one", "C"),
        ("the one from Dosa Junction 7", "B"),
        ("the one for ₹120", "A"),
        ("the cheapest one", "A"),
        ("the spiciest", "C"),
        ("the cheaper dosa", "B"),
        ("upma and the mysore masala dosa", "AC"),
    ],
)
def test_one_of_three_is_clear(text, ids):
    meant = dishes_meant(text, [RAVA, MASALA, MYSORE], MENU)
    assert meant.clear == set(ids) and meant.open == set()


def test_one_is_clear_and_the_other_is_open():
    meant = dishes_meant("an upma and a dosa", [RAVA, MASALA, MYSORE], MENU)
    assert meant.clear == {"A"} and meant.open == {"B", "C"}


def test_the_same_dish_at_two_restaurants_is_open():
    there = dish("D", "Masala Dosa", "Masala House 3", 99)
    assert dishes_meant("masala dosa", [MASALA, there], MENU).open == {"B", "D"}
    text = "masala dosa from masala house 3"
    assert dishes_meant(text, [MASALA, there], MENU).clear == {"D"}


def test_sizes():
    small, large = dish("E", "Rava Upma (Regular)"), dish("F", "Rava Upma (Large)")
    assert dishes_meant("rava upma", [small, large], MENU).open == {"E", "F"}
    assert dishes_meant("the large one", [small, large], MENU).clear == {"F"}


def test_a_dish_that_is_not_on_the_list():
    meant = dishes_meant("add a gulab jamun", [RAVA, MASALA], MENU)
    assert meant.clear == set() and meant.open == set()
    elsewhere = dishes_meant("masala dosa from Biryani Co 4", [RAVA, MASALA], MENU)
    assert elsewhere.clear == set() and elsewhere.open == set()


def test_the_whole_name_of_another_dish_does_not_fit():
    """ "Masala dosa" is a dish of its own, also when the list has only the Mysore one."""
    meant = dishes_meant("masala dosa", [RAVA, MYSORE], MENU)
    assert meant.clear == set() and meant.open == set()
    assert dishes_meant("the dosa", [RAVA, MYSORE], MENU).clear == {"C"}


def test_not_that_one():
    assert "B" not in dishes_meant("not the masala dosa", [RAVA, MASALA], MENU).clear


@pytest.mark.parametrize(
    ("text", "other"),
    [
        ("masala dosa from Dosa Junction 7", "Dosa Junction 7"),
        ("Dosa Junction 7 se masala dosa", "Dosa Junction 7"),
        ("masala dosa from Chaat Hub 1", None),
        ("masala dosa from Chaat Hub 1 or Dosa Junction 7", None),
        ("masala dosa, not from Dosa Junction 7", None),
        ("masala dosa, Dosa Junction 7 se nahi", None),
        ("masala dosa", None),
    ],
)
def test_another_restaurant_than_they_said(text, other):
    assert other_place(text, "Chaat Hub 1", MENU) == other


# "No paneer, show me something else": an AI may send the paneer as the dish they want


@pytest.mark.parametrize(
    ("text", "food"),
    [
        ("paneer nahi chahiye, kuch aur dikhao", "paneer"),
        ("no paneer, show me something else", "Paneer"),
        ("not the masala dosa, something else", "masala dosa"),
        ("not the butter chicken", "butter chicken"),
        ("पनीर नहीं चाहिए", "paneer"),
    ],
)
def test_a_food_that_they_only_refuse(text, food):
    assert is_only_refused(text, food, MENU)


@pytest.mark.parametrize(
    ("text", "food"),
    [
        ("something with paneer", "paneer"),
        ("no paneer, a masala dosa please", "masala dosa"),
        ("no peanut lemon rice", "lemon rice"),  # lemon rice is what they want
        ("lemon rice, no peanuts", "lemon rice"),
        ("not this paneer, another paneer", "paneer"),
        ("no butter chicken, but chicken biryani", "chicken biryani"),
        ("egg fried rice without egg", "egg fried rice"),
        ("no pizza here?", "pizza"),
        ("show me something else", "paneer"),
    ],
)
def test_a_food_that_they_may_want(text, food):
    assert not is_only_refused(text, food, MENU)
