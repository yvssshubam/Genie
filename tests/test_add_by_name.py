"""Genie adds a dish at once only when the message names one. Our code checks it, not the AI.

The fake AI here does what a real one did on 26 December: it adds whatever it likes.
"""

from contextlib import ExitStack

import pytest
from sqlalchemy import select

from app.db.models import Dish, Restaurant
from app.db.session import transaction
from tests.helpers import FakeAI, changed, only_version, open_chat
from tests.test_cart_changes import cart, put
from tests.test_chat import DOSA, add, count_orders
from tests.test_waiter import ask, look, shown, text_of

PLACE = "Dosa Junction 7"
WHICH = "I'm not sure which one you mean:"


def details(dish_id: str) -> tuple[str, str, int]:
    with transaction() as db:
        dish = db.get_one(Dish, dish_id)
        return dish.name, db.get_one(Restaurant, dish.restaurant_id).name, dish.price


def dish_at(place: str, name: str) -> str:
    query = select(Dish.id).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    with transaction() as db:
        found = query.where(Restaurant.name == place, Dish.name.startswith(name))
        return db.scalars(found.order_by(Dish.id)).first()


def picked_for(dish_id: str) -> str:
    """The words after they named it from the list."""
    name, place, price = details(dish_id)
    return f"{name} from {place}, total ₹{price}. Shall I order it?"


def question_for(dish_id: str, quantity: int = 1) -> str:
    name, place, price = details(dish_id)
    return f"Shall I order {quantity} {name} from {place} for ₹{price * quantity}?"


@pytest.fixture
def visitor(server):
    return open_chat(server, diet="nonveg", allergies=["peanut"], city="Bengaluru")


# "Whatever they recommend"


@pytest.mark.parametrize(
    "text",
    [
        f"order from {PLACE}, whatever they recommend",
        f"{PLACE} se jo bhi accha ho mangwa do",
        "डोसा जंक्शन 7 से कुछ भी अच्छा मंगवा दो",
    ],
)
def test_whatever_they_recommend_shows_three(visitor, play, text):
    """The AI sends add_it_now, and would add the first dish next. It is not asked again."""
    ask(visitor, play, text, look(add_it_now=True, restaurant_name=PLACE))
    assert len(shown(visitor)) == 3 and cart(visitor) == {}
    assert visitor.last()["preview_id"] is None


def test_the_heading_says_what_they_are(visitor, play):
    text = f"order from {PLACE}, whatever they recommend"
    ask(visitor, play, text, look(add_it_now=True, restaurant_name=PLACE))
    assert text_of(visitor).startswith(f"These are the top rated dishes at {PLACE} that fit you:")


def test_an_ai_that_adds_without_a_list(visitor, play):
    """It is told to search, and then the person chooses."""
    sweet = dish_at(PLACE, "Gulab Jamun")
    ai = play(FakeAI([add(sweet)], look(add_it_now=True, restaurant_name=PLACE)))
    visitor.say(f"order from {PLACE}, whatever they recommend")
    assert ai.script == [] and "names no such dish" in str(ai.requests[-1])
    assert cart(visitor) == {} and len(shown(visitor)) == 3


def test_an_ai_that_searches_and_adds_in_one_answer(visitor, play):
    sweet = dish_at(PLACE, "Gulab Jamun")
    both = [*look(add_it_now=True, restaurant_name=PLACE), add(sweet)]
    play(FakeAI(both, "I added it."))
    visitor.say(f"order from {PLACE}, whatever they recommend")
    assert cart(visitor) == {} and visitor.last()["preview_id"] is None
    assert len(shown(visitor)) == 3


# A named dish is still added at once


@pytest.mark.parametrize(
    "text",
    [
        f"order gulab jamun from {PLACE}",
        f"gulab jamn from {PLACE} please",
        f"{PLACE} se ek gulab jamun order karna hai",
        "डोसा जंक्शन 7 से एक गुलाब जामुन मंगवा दो",
    ],
)
def test_a_named_dish_is_added_at_once(visitor, play, text):
    sweet = dish_at(PLACE, "Gulab Jamun")
    price = details(sweet)[2]
    call = look(True, restaurant_name=PLACE, query="gulab jamun", max_price=price)
    with only_version(sweet):
        ask(visitor, play, text, call, [add(sweet)])
    assert cart(visitor) == {sweet: 1} and visitor.last()["preview_id"]
    assert count_orders(visitor) == 0


def test_another_dish_than_the_named_one_is_not_added(visitor, play):
    other = dish_at(PLACE, "Gulab Jamun")
    ai = play(FakeAI([add(other)], "Which dosa do you like?"))
    visitor.say("one masala dosa please")
    assert ai.script == [] and cart(visitor) == {}


# After a list


@pytest.fixture
def two_dosas(server, play):
    """A list with two dosas, and the ids of all dishes on it."""
    chat = open_chat(server, diet="nonveg")
    ask(chat, play, "dosa", look(query="dosa"))
    return chat, shown(chat)


# Our code reads the first two. The others have more words, or no name, so the AI reads them.
ADD_DOSA = [
    ("add dosa", False),
    ("the dosa please", False),
    ("add dosa yaar, bahut bhookh lagi hai", True),
    ("add that", True),
    ("yes", True),
]


@pytest.mark.parametrize(("text", "needs_ai"), ADD_DOSA)
def test_several_fit_so_we_ask(two_dosas, play, text, needs_ai):
    chat, on_screen = two_dosas
    assert len(on_screen) > 1
    ask(chat, play, text, *([[add(on_screen[0])]] if needs_ai else []))
    assert cart(chat) == {} and chat.last()["preview_id"] is None
    assert set(shown(chat)) == set(on_screen)
    if "yaar" not in text:  # that one is answered in Hinglish
        assert text_of(chat).startswith(WHICH)
        assert text_of(chat).endswith("Which one would you like?")


@pytest.mark.parametrize(("text", "needs_ai"), ADD_DOSA)
def test_only_one_fits_so_it_is_added(server, one_version, play, text, needs_ai):
    chat = open_chat(server)
    name, place, price = details(DOSA)
    call = look(query=name, restaurant_name=place, max_price=price)
    ask(chat, play, f"do you have {name} at {place}?", call)
    assert shown(chat) == [DOSA]
    ask(chat, play, text, *([[add(DOSA)]] if needs_ai else []))
    assert cart(chat) == {DOSA: 1}
    if "yaar" not in text:
        words = question_for(DOSA) if needs_ai else picked_for(DOSA)
        assert text_of(chat).endswith(words)


def test_only_the_dishes_that_fit_are_asked_about(visitor, play):
    """The list has a dessert too. "Add dosa" can't mean that one."""
    calls = look(query="dosa") + look(query="gulab jamun")
    ask(visitor, play, "a dosa and a gulab jamun", calls)
    names = {one: details(one)[0] for one in shown(visitor)}
    dosas = {one for one, name in names.items() if "Dosa" in name}
    assert len(dosas) > 1 and len(dosas) < len(names)
    ask(visitor, play, "add dosa")
    assert set(shown(visitor)) == dosas and cart(visitor) == {}


def test_the_second_one(two_dosas, play):
    chat, on_screen = two_dosas
    ask(chat, play, "the second one", [add(on_screen[1])])
    assert cart(chat) == {on_screen[1]: 1}
    assert text_of(chat).endswith(question_for(on_screen[1]))


def test_the_second_one_when_the_ai_takes_the_first(two_dosas, play):
    chat, on_screen = two_dosas
    ask(chat, play, "doosra wala", [add(on_screen[0])])
    assert cart(chat) == {on_screen[1]: 1}


def test_the_number_is_kept_while_we_ask(two_dosas, play):
    chat, on_screen = two_dosas
    ask(chat, play, "add two dosas")
    assert cart(chat) == {}
    ask(chat, play, "the first one", [add(shown(chat)[0])])
    assert cart(chat) == {on_screen[0]: 2}


def test_you_choose_is_still_our_first_pick(two_dosas, play):
    chat, on_screen = two_dosas
    ask(chat, play, "you choose", [add(on_screen[0])])
    assert cart(chat) == {on_screen[0]: 1}


def test_the_question_in_hinglish(two_dosas, play):
    chat, on_screen = two_dosas
    ask(chat, play, "mujhe dosa chahiye, add kar do")
    assert cart(chat) == {} and text_of(chat).endswith("Kaunsi chahiye?")
    assert text_of(chat).startswith("Mujhe pakka nahi pata ki aap kaunsi chahte hain:")


def test_one_dosa_in_hinglish(server, one_version, play):
    chat = open_chat(server)
    name, place, price = details(DOSA)
    ask(chat, play, f"{name}?", look(query=name, restaurant_name=place, max_price=price))
    ask(chat, play, "dosa add kar do")
    assert cart(chat) == {DOSA: 1} and text_of(chat).endswith("Order kar doon?")


# What is in the cart already


def test_make_it_two_and_one_more(server, play):
    """One is in the cart, so its version is known: "one more" asks nothing."""
    chat = open_chat(server)
    put(chat, D0001=1)
    ask(chat, play, "make it two")
    assert cart(chat) == {DOSA: 2} and text_of(chat).endswith(question_for(DOSA, 2))
    ask(chat, play, "one more", [add(DOSA)])
    assert cart(chat) == {DOSA: 3}
    ask(chat, play, "remove it", [add(DOSA, quantity=0, mode="set")], "Done.")
    assert cart(chat) == {}


def test_a_yes_to_clearing_the_cart_adds_that_dish(visitor, play):
    """The "yes" names no dish. It answers our question about exactly one."""
    sweet = dish_at(PLACE, "Gulab Jamun")
    put(visitor, **{sweet: 1})
    with transaction() as db:
        mine = db.get_one(Dish, sweet).restaurant_id
        query = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        query = query.where(Restaurant.city == "Bengaluru", Restaurant.is_open, Dish.available)
        query = query.where(Dish.name.startswith("Medu Vada"), Dish.restaurant_id != mine)
        other = db.scalars(query.order_by(Dish.id)).first().id
    play(FakeAI([add(other)], "That is another restaurant. Shall I clear your cart?"))
    with only_version(other):
        visitor.say("one medu vada")
    assert cart(visitor) == {sweet: 1}
    ask(visitor, play, "yes", [add(other, replace_cart=True)])
    assert cart(visitor) == {other: 1}


# The question before the yes


def test_the_question_names_every_dish_the_restaurant_and_the_price(server, play):
    chat = open_chat(server)
    put(chat, D0001=2, D0007=1)
    _, place, price = details(DOSA)
    total = 2 * price + details("D0007")[2]
    ask(chat, play, "show my order", [("preview_order", {})])
    assert text_of(chat).endswith(
        f"Shall I order 2 Mysore Masala Dosa and 1 Medu Vada from {place} for ₹{total}?"
    )


def test_the_same_in_hinglish(server, play):
    chat = open_chat(server)
    put(chat, D0001=1)
    ask(chat, play, "mera order dikhao", [("preview_order", {})])
    name, place, price = details(DOSA)
    assert text_of(chat) == (
        f"Yeh raha aapka order. Kya main {place} se 1 {name} ₹{price} mein order kar doon?"
    )


def test_the_second_question_names_them_too(server, play):
    chat = open_chat(server, budget=300)
    put(chat, D0001=1)
    ask(chat, play, "show my order", [("preview_order", {})])
    ask(chat, play, "yes")
    name, place, price = details(DOSA)
    asked = f"Shall I order 1 {name} from {place} for exactly ₹{price}?"
    assert text_of(chat).endswith(asked) and count_orders(chat) == 0


def test_the_question_for_the_address_names_them_too(server, play):
    chat = open_chat(server, address_text="")
    put(chat, D0001=1)
    ask(chat, play, "show my order", [("preview_order", {})])
    name, place, price = details(DOSA)
    assert text_of(chat) == (
        f"Your order is 1 {name} from {place} for ₹{price}. "
        "Where should we deliver? Please type it in the box below."
    )


# "Masala dosa", where only Mysore Masala Dosa can be had

HUB = "Chaat Hub 1"


def dosas_at(place: str, name: str) -> list[str]:
    query = select(Dish.id).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    with transaction() as db:
        found = query.where(Restaurant.name == place, Dish.name.startswith(name))
        return list(db.scalars(found))


@pytest.fixture
def only_mysore(server):
    """The restaurant sells one Mysore Masala Dosa and no Masala Dosa while a test runs."""
    others = [one for one in dosas_at(HUB, "Mysore Masala Dosa") if one != DOSA]
    with ExitStack() as stack:
        for dish_id in [*dosas_at(HUB, "Masala Dosa"), *others]:
            stack.enter_context(changed(Dish, dish_id, name="Lassi"))
        yield open_chat(server)


@pytest.mark.parametrize(
    "calls",
    [
        # The AI looks for it, and wants to add what it finds
        [look(True, query="masala dosa", restaurant_name=HUB)],
        [look(False, query="masala dosa", restaurant_name=HUB)],
        [[*look(True, query="masala dosa", restaurant_name=HUB), add(DOSA)]],
        # It adds the other dish without a search
        [[add(DOSA)]],
        # It says openly that it takes the other one
        [look(True, query="mysore masala dosa", restaurant_name=HUB)],
    ],
)
def test_masala_dosa_where_only_mysore_is_sold(only_mysore, play, calls):
    chat = only_mysore
    ask(chat, play, f"one masala dosa from {HUB}", *calls)
    assert cart(chat) == {} and chat.last()["preview_id"] is None
    lines = [line for line in text_of(chat).split("\n") if line]
    assert lines[0] == f"There is no Masala Dosa at {HUB}. This is the closest:"
    assert "Mysore Masala Dosa" in lines[1]
    assert lines[-1] == "Shall I add it to your cart?" and shown(chat) == [DOSA]
    ask(chat, play, "yes", [add(DOSA)])
    assert cart(chat) == {DOSA: 1} and text_of(chat).endswith(question_for(DOSA))


def test_the_same_in_hinglish_letters(only_mysore, play):
    call = look(True, query="masala dosa", restaurant_name=HUB)
    ask(only_mysore, play, f"{HUB} se ek masala dosa mangwa do", call)
    assert cart(only_mysore) == {}
    first = f"{HUB} mein Masala Dosa nahi hai. Sabse kareeb yeh hai:"
    assert text_of(only_mysore).startswith(first)
    assert text_of(only_mysore).endswith("Cart mein daal doon?")


def test_masala_dosa_is_sold_out(server, play):
    """It is on the menu, so "there is no Masala Dosa" would be wrong."""
    chat = open_chat(server)
    with ExitStack() as stack:
        for dish_id in dosas_at(HUB, "Masala Dosa"):
            stack.enter_context(changed(Dish, dish_id, available=False))
        call = look(True, query="masala dosa", restaurant_name=HUB)
        ask(chat, play, f"one masala dosa from {HUB}", call)
    first = f"No Masala Dosa at {HUB} fits right now. These are the closest:"
    assert text_of(chat).startswith(first) and cart(chat) == {}
    assert set(shown(chat)) == set(dosas_at(HUB, "Mysore Masala Dosa"))
    assert text_of(chat).endswith("Which one would you like?")


# A named dish with more than one version: Genie never picks one itself


@pytest.mark.parametrize(
    "calls",
    [
        [[add(DOSA)]],  # the AI picks one itself
        [look(True, query="mysore masala dosa", restaurant_name=HUB)],
        [look(True, query="mysore masala dosa", restaurant_name=HUB, prefer="cheapest")],
        [look(True, query="mysore masala dosa"), [add(DOSA)]],
        [[*look(True, query="mysore masala dosa", restaurant_name=HUB, max_price=400), add(DOSA)]],
    ],
)
def test_a_named_dish_with_three_versions(server, play, calls):
    chat = open_chat(server)
    ask(chat, play, f"one mysore masala dosa from {HUB}", *calls)
    versions = dosas_at(HUB, "Mysore Masala Dosa")
    assert cart(chat) == {} and chat.last()["preview_id"] is None
    assert len(versions) == 3 and set(shown(chat)) == set(versions)
    text = text_of(chat)
    assert text.startswith(f"{HUB} has more than one version:")
    assert text.count("Mysore Masala Dosa") == 3 and text.count(", ₹343. Spice ") == 3
    assert text.endswith("Which one would you like?")
    second = shown(chat)[1]
    ask(chat, play, "the second one", [add(second)])
    assert cart(chat) == {second: 1}


def test_masala_dosa_where_the_mysore_one_has_three_versions(server, play):
    """Not sold there, and the closest dish has versions: all of them, and one question."""
    chat = open_chat(server)
    with ExitStack() as stack:
        for dish_id in dosas_at(HUB, "Masala Dosa"):
            stack.enter_context(changed(Dish, dish_id, name="Lassi"))
        ask(chat, play, f"one masala dosa from {HUB}", [add(DOSA)])
    first = f"There is no Masala Dosa at {HUB}. These are the closest:"
    assert text_of(chat).startswith(first) and cart(chat) == {}
    assert set(shown(chat)) == set(dosas_at(HUB, "Mysore Masala Dosa"))
    assert text_of(chat).endswith("Which one would you like?")


@pytest.mark.parametrize(
    ("words", "dish_id"),
    [
        ("mysore masala dosa (large)", "D0025"),
        ("the spiciest mysore masala dosa", "D0012"),
        ("mysore masala dosa with spice 5", "D0012"),
        ("the cheapest rava upma", "D0009"),
        ("rava upma for ₹286", "D0004"),
        ("rava upma under 250", "D0009"),
    ],
)
def test_words_that_leave_one_version(server, play, words, dish_id):
    """The AI takes the wrong version, and the person's own words decide."""
    chat = open_chat(server)
    wrong = "D0001" if "dosa" in words else "D0003"
    ask(chat, play, f"{words} from {HUB}", [add(wrong)])
    assert cart(chat) == {dish_id: 1}


def test_a_limit_that_leaves_two_versions(server, play):
    chat = open_chat(server)
    ask(chat, play, f"rava upma under 300 from {HUB}", [add("D0004")])
    assert cart(chat) == {} and set(shown(chat)) == {"D0004", "D0009"}


@pytest.mark.parametrize("before", ["something under 200", "something under 300", None])
def test_a_limit_that_leaves_no_version(server, play, before):
    """All three cost ₹343. The AI's own pick doesn't count then either."""
    chat = open_chat(server)
    if before:
        ask(chat, play, before, look(max_price=int(before[-3:])))
    words = "mysore masala dosa" if before else "mysore masala dosa under 200"
    ask(chat, play, f"{words} from {HUB}", [add(DOSA)])
    assert cart(chat) == {} and set(shown(chat)) == set(dosas_at(HUB, "Mysore Masala Dosa"))


def test_no_masala_dosa_in_the_whole_city(server, play):
    chat = open_chat(server)
    query = select(Dish.id).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    query = query.where(Restaurant.city == "Bengaluru", Dish.name.startswith("Masala Dosa"))
    with transaction() as db:
        ids = list(db.scalars(query))
    with ExitStack() as stack:
        for dish_id in ids:
            stack.enter_context(changed(Dish, dish_id, name="Lassi"))
        ask(chat, play, "one masala dosa please", [add(DOSA)])
    assert text_of(chat).startswith("There is no Masala Dosa in Bengaluru. These are the closest:")
    assert cart(chat) == {} and DOSA in shown(chat)


def test_the_real_masala_dosa_is_shown_when_there_is_one(server, play):
    """The AI takes the wrong dish, and other restaurants do have a Masala Dosa."""
    chat = open_chat(server)
    ask(chat, play, "one masala dosa please", [add(DOSA)])
    names = {details(one)[0].partition(" (")[0] for one in shown(chat)}
    assert names == {"Masala Dosa"} and cart(chat) == {}


# A named dish, but from another restaurant than they said


NOT_THERE = "This restaurant doesn't have what you asked for."


@pytest.mark.parametrize(
    ("calls", "words"),
    [
        ([[add("D0018")]], NOT_THERE),
        ([[add(DOSA)]], NOT_THERE),
        (
            [look(True, query="masala dosa")],  # and then the AI is stopped
            "There is no Masala Dosa at Dosa Junction 7. These restaurants have it:",
        ),
        ([look(True, query="masala dosa", restaurant_name="Dosa Junction 7"), "Hm."], NOT_THERE),
    ],
)
def test_the_named_restaurant_does_not_sell_it(server, play, calls, words):
    chat = open_chat(server)
    ask(chat, play, "one masala dosa from Dosa Junction 7", *calls)
    assert cart(chat) == {} and chat.last()["preview_id"] is None
    assert words in text_of(chat) and len(shown(chat)) >= 2 and text_of(chat).endswith("?")


def test_the_ai_takes_the_dish_from_another_restaurant(server, play):
    """Both sell it. They see the one from the restaurant that they said."""
    chat = open_chat(server)
    ask(chat, play, "one gulab jamun from Dosa Junction 7", [add(dish_at_another("Gulab Jamun"))])
    assert cart(chat) == {} and shown(chat)
    assert {details(one)[1] for one in shown(chat)} == {"Dosa Junction 7"}


def dish_at_another(name: str) -> str:
    with transaction() as db:
        found = select(Dish.id).join(Restaurant).where(Dish.name.startswith(name))
        there = Restaurant.name != "Dosa Junction 7", Restaurant.city == "Bengaluru"
        return db.scalars(found.where(*there, Dish.available).order_by(Dish.id)).first()
