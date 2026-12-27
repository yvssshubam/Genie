"""Changes to the cart in Genie's chat: "make it two", and swapping a dish.

The AI is a fake that only sends words, so these tests show what our own code decides.
"""

import pytest

from app.db.models import Dish
from app.db.session import transaction
from tests.helpers import TWO_DOSAS, Assistant, FakeAI, changed, only_version, open_chat
from tests.test_chat import DOSA, VADA, add, count_orders, items_of, with_preview
from tests.test_waiter import ask, buttons, last_search, look, shown, text_of

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")


def put(chat, **quantities) -> None:
    """Fills the cart on the website, so Genie has changed nothing yet: put(chat, D0001=2)."""
    for dish_id, quantity in quantities.items():
        for _ in range(quantity):
            answer = chat.browser.post("/api/cart/add", json={"dish_id": dish_id})
            assert answer.status_code == 200, answer.text


def cart(chat) -> dict[str, int]:
    items = chat.browser.get("/api/cart").json()["items"]
    return {item["dish_id"]: item["quantity"] for item in items}


def price_of(dish_id: str) -> int:
    with transaction() as db:
        return db.get_one(Dish, dish_id).price


# "Make it two" (no AI reads it: `ask` without calls fails when an AI is asked)


def test_make_it_two_with_an_empty_cart(server, play):
    chat = open_chat(server, city="Delhi")
    ask(chat, play, "make it two")
    assert text_of(chat) == "Your cart is empty. What would you like two of?"
    assert buttons(chat)[:2] == ["Mild", "Spicy"]
    assert cart(chat) == {} and count_orders(chat) == 0


def test_only_buttons_that_the_city_has(server, play):
    chat = open_chat(server, city="Mumbai")
    ask(chat, play, "make it two")
    assert "Spicy" in buttons(chat) and "Sweet" not in buttons(chat)


def test_the_two_is_remembered_until_a_dish_is_picked(server, play):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    ask(chat, play, "masala dosa", look(query="masala dosa"))
    first = shown(chat)[0]
    ask(chat, play, "the first one", [add(first)])  # the AI forgot the two
    assert cart(chat) == {first: 2}
    assert items_of(chat.last()["preview_id"], chat) == {first: 2}


def test_the_two_counts_once(server, play):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    ask(chat, play, "the Mysore masala dosa", [add(DOSA)])
    ask(chat, play, "and a medu vada", [add(VADA)])
    assert cart(chat) == {DOSA: 2, VADA: 1}


def test_the_two_is_kept_after_a_tap_on_a_button(server, play):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    ask(chat, play, "Spicy")
    first = shown(chat)[0]
    ask(chat, play, "you choose", [add(first, quantity=1)])
    assert cart(chat) == {first: 2}


@pytest.mark.parametrize(
    ("text", "sent", "expected"),
    [
        ("three mysore masala dosas", 3, 3),  # another number wins
        ("just one mysore masala dosa", 1, 1),
        ("the mysore masala dosa", 1, 2),
    ],
)
def test_another_number_replaces_the_two(server, play, text, sent, expected):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    ask(chat, play, text, [add(DOSA, quantity=sent)])
    assert cart(chat) == {DOSA: expected}


def test_a_refused_dish_does_not_use_up_the_two(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "make it two")
    ask(chat, play, "bhel puri", [add("D2701")])  # it lists peanut
    ask(chat, play, "then the mysore masala dosa", [add(DOSA)])
    assert cart(chat) == {DOSA: 2}


def test_one_dish_becomes_two_and_never_four(server, play):
    chat = open_chat(server)
    put(chat, D0001=1)
    for text in ("make it two", "Make it 2 please!"):
        ask(chat, play, text)
        assert cart(chat) == {DOSA: 2}
        assert text_of(chat) == (
            f"That's 2 Mysore Masala Dosa now.\nHere is your order. {TWO_DOSAS}"
        )
    assert count_orders(chat) == 0


def test_it_works_without_any_ai(server, play, monkeypatch):
    chat = open_chat(server)
    put(chat, D0001=1)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    chat.say("make it three")
    assert cart(chat) == {DOSA: 3}


def test_two_dishes_and_a_question(server, play):
    chat = open_chat(server)
    put(chat, D0001=1, D0006=1)
    ask(chat, play, "make it two")
    assert text_of(chat) == "Which one do you want two of?"
    names = buttons(chat)
    assert len(names) == 2 and names[0] == "Mysore Masala Dosa"
    assert cart(chat) == {DOSA: 1, VADA: 1}
    ask(chat, play, names[1])  # a tap
    assert cart(chat) == {DOSA: 1, VADA: 2}
    assert chat.last()["preview_id"] and count_orders(chat) == 0


def test_two_versions_of_a_dish_get_different_buttons(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0601=1, D0604=1)  # both are called Kadai Paneer, and cost the same
    ask(chat, play, "make it two")
    assert len(set(buttons(chat))) == 2
    ask(chat, play, buttons(chat)[1])
    assert cart(chat) == {"D0601": 1, "D0604": 2}


def test_the_dish_that_genie_just_added(server, play):
    chat = open_chat(server)
    put(chat, D0001=1)
    ask(chat, play, "a medu vada too", [add(VADA)])
    ask(chat, play, "make it two")
    assert cart(chat) == {DOSA: 1, VADA: 2}
    assert text_of(chat).startswith("That's 2 Medu Vada")


def test_after_another_message_it_is_not_just_added_any_more(server, play):
    chat = open_chat(server)
    put(chat, D0001=1)
    ask(chat, play, "a medu vada too", [add(VADA)])
    ask(chat, play, "hello", "Hello!")
    ask(chat, play, "make it two")
    assert "Which one" in text_of(chat)
    assert cart(chat) == {DOSA: 1, VADA: 1}


def test_two_dishes_added_at_once_and_a_question(server, play):
    chat = open_chat(server)
    ask(chat, play, "a mysore masala dosa and a medu vada", [add(complete=False), add(VADA)])
    ask(chat, play, "make it two")
    assert "Which one" in text_of(chat)


@pytest.mark.parametrize("text", ["make it two", "yes but make it two", "ok, make that 2"])
def test_it_is_a_change_and_never_a_yes(server, play, text):
    chat = open_chat(server)
    with_preview(chat, play)
    old = chat.last()["preview_id"]
    ask(chat, play, text)
    assert count_orders(chat) == 0
    assert chat.last()["preview_id"] not in (None, old)
    assert chat.browser.get(f"/api/previews/{old}").json()["problem"]["code"] == "CART_CHANGED"
    refused = chat.browser.post(f"/api/previews/{old}/approve")
    assert refused.status_code == 409 and refused.json()["code"] == "CART_CHANGED"
    chat.say("yes")
    assert count_orders(chat) == 1
    assert chat.last()["text"].startswith("Order placed: 2 ")


def test_a_total_above_a_price_they_named(server, play):
    chat = open_chat(server)
    # The AI understood a limit that our code didn't read as a budget.
    ask(chat, play, "a dosa for 350 rupees at most", look(query="dosa", max_price=350))
    ask(chat, play, "Mysore masala dosa from Chaat Hub 1", [add(DOSA)])
    ask(chat, play, "make it two")
    assert text_of(chat) == (
        "That's 2 Mysore Masala Dosa now.\nThe total is ₹686, ₹336 over the ₹350 you named.\n"
        f"Here is your order. {TWO_DOSAS}"
    )


def test_a_total_above_the_budget_is_said_once(server, play):
    chat = open_chat(server)
    ask(chat, play, "a dosa under 350", look(query="dosa", max_price=350))
    ask(chat, play, "Mysore masala dosa from Chaat Hub 1", [add(DOSA)])
    ask(chat, play, "make it two")
    assert text_of(chat) == (
        "That's 2 Mysore Masala Dosa now.\n"
        "Here is your order: 2 Mysore Masala Dosa from Chaat Hub 1. "
        "The total is ₹686, ₹336 over your ₹350 budget. Is that okay?"
    )
    chat.say("yes")
    assert count_orders(chat) == 0  # above the budget it needs the second yes


def test_an_answer_to_the_budget_question_is_not_a_quantity(server, play):
    chat = open_chat(server, budget=200)
    put(chat, D0001=1)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert "usual budget" in text_of(chat)
    ask(chat, play, "make it 40", "Fine.")
    assert chat.page()["budget"] == 40 and cart(chat) == {DOSA: 1}


def test_a_dish_that_was_sold_out_meanwhile(server, play):
    chat = open_chat(server)
    put(chat, D0001=1)
    with changed(Dish, DOSA, available=False):
        ask(chat, play, "make it two")
    assert "not available right now" in text_of(chat)
    assert chat.last()["preview_id"] is None and cart(chat) == {DOSA: 1}


def test_the_ai_is_told_about_the_two(server, play):
    chat = open_chat(server)
    ask(chat, play, "make it two")
    ai = play(FakeAI("Hello."))
    chat.say("hello")
    assert "They want 2 of the next dish they choose." in ai.instructions


# Swapping a dish. R025 is Dosa Co 25, in Bengaluru

PANEER = "D0601"  # Kadai Paneer, 272 rupees, Spice 4
ASK_ELSEWHERE = "Keep it, or shall I look at another restaurant?"


def swap(words="paneer", **wishes):
    """The search call of Genie's AI for "swap the paneer for ..."."""
    return look(swap_out=words, **wishes)


@pytest.fixture
def paneer_chat(server):
    """2 Kadai Paneer in the cart of a vegetarian with a peanut allergy."""
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    put(chat, D0601=2)
    return chat


def swap_paneer(chat, play, **wishes) -> None:
    ask(chat, play, "swap the paneer for something less spicy", swap(**wishes))


# The AI may send its own number for "less spicy". Our code takes it from the dish in the cart.
@pytest.mark.parametrize("sent", [{}, {"spice_max": 2}, {"spice_max": 5}, {"spice_min": 4}])
def test_swap_for_something_less_spicy(paneer_chat, play, sent):
    chat = paneer_chat
    swap_paneer(chat, play, **sent)
    assert shown(chat) == ["D0621", "D0609", "D0605"]
    text = text_of(chat)
    assert text.startswith("Less spicy than Kadai Paneer, also from Dosa Co 25:")
    assert "1. Paneer Butter Masala (Regular), ₹409. Spice 2," in text
    assert "2. Aloo Paratha (Combo), ₹341. Spice 3," in text
    assert "3. Dal Makhani, ₹341. Spice 1," in text
    assert "No listed peanut." in text and text.endswith("Which one would you like?")
    assert cart(chat) == {PANEER: 2}  # nothing changes before they pick
    assert chat.last()["preview_id"] is None


# What a real AI sent, two times. No query here is the name of the new dish.
@pytest.mark.parametrize(("words", "query"), [("Kadai Paneer", "paneer"), ("paneer", "kam teekha")])
def test_a_swap_in_hinglish(paneer_chat, play, words, query):
    sent = swap(words, last="change", query=query, spice_max=2, feeling="other")
    ask(paneer_chat, play, "paneer ki jagah kuch kam teekha do", sent)
    assert shown(paneer_chat) == ["D0621", "D0609", "D0605"]


def test_the_ai_forgot_to_say_which_dish(paneer_chat, play):
    ask(paneer_chat, play, "swap it for something less spicy", look(spice_max=2))
    assert shown(paneer_chat) == ["D0621", "D0609", "D0605"]


def test_the_same_kind_of_dish_but_less_spicy(paneer_chat, play):
    text = "swap the paneer for a less spicy paneer"
    ask(paneer_chat, play, text, swap(query="paneer"))
    with transaction() as db:
        names = [db.get_one(Dish, one).name for one in shown(paneer_chat)]
    assert names and all("Paneer" in name for name in names)


@pytest.mark.parametrize(
    "sent",
    [{}, {"quantity": 1}, {"quantity": 1, "mode": "set"}, {"replaces_dish_id": PANEER}],
)
def test_the_last_one_takes_its_place(paneer_chat, play, sent):
    chat = paneer_chat
    swap_paneer(chat, play)
    ai = ask(chat, play, "the last one", [add("D0605", **sent)])
    assert "In the newest message the person means dish 3." in ai.instructions
    assert "to replace Kadai Paneer (dish_id D0601)" in ai.instructions
    assert cart(chat) == {"D0605": 2}
    assert text_of(chat) == (
        "I swapped Kadai Paneer for Dal Makhani. The total went up from ₹544 to ₹682.\n"
        "Here is your order. Shall I order 2 Dal Makhani from Dosa Co 25 for ₹682?"
    )
    assert count_orders(chat) == 0


def test_a_swap_with_another_number(paneer_chat, play):
    swap_paneer(paneer_chat, play)
    ask(paneer_chat, play, "the last one, but just one", [add("D0605", quantity=1)])
    assert cart(paneer_chat) == {"D0605": 1}
    assert "went up" not in text_of(paneer_chat)


def test_you_choose_says_which_one(paneer_chat, play):
    swap_paneer(paneer_chat, play)
    ask(paneer_chat, play, "you choose", [add("D0621")])
    assert cart(paneer_chat) == {"D0621": 2}
    assert "I swapped Kadai Paneer for Paneer Butter Masala (Regular)." in text_of(paneer_chat)


def test_the_swap_is_also_told_without_a_preview(paneer_chat, play):
    swap_paneer(paneer_chat, play)
    ask(paneer_chat, play, "the last one", [add("D0605", complete=False)], "Anything else?")
    assert "The total went up from ₹544 to ₹682." in text_of(paneer_chat)


def test_an_old_preview_never_survives_a_swap(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "order it", [("preview_order", {})])
    old = chat.last()["preview_id"]
    swap_paneer(chat, play)
    ask(chat, play, "the last one", [add("D0605")])
    refused = chat.browser.post(f"/api/previews/{old}/approve")
    assert refused.status_code == 409 and refused.json()["code"] == "CART_CHANGED"
    assert chat.last()["preview_id"] not in (None, old)


def test_two_paneer_dishes_and_a_question(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    put(chat, D0601=2, D0621=1)
    # Also when the AI has decided by itself which one they mean.
    swap_paneer(chat, play, words="Kadai Paneer")
    assert text_of(chat) == "Which one shall I swap?"
    assert buttons(chat) == ["Kadai Paneer", "Paneer Butter Masala (Regular)"]
    assert shown(chat) == []
    ask(chat, play, "Kadai Paneer")  # a tap: no AI
    assert text_of(chat).startswith("Less spicy than Kadai Paneer")
    assert "D0621" not in shown(chat)  # it is in the cart already
    ask(chat, play, "the first one", [add(first := shown(chat)[0])])
    assert cart(chat) == {"D0621": 1, first: 2}


def test_a_full_name_needs_no_question(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0601=1, D0621=1)
    text = "swap the kadai paneer for something less spicy"
    ask(chat, play, text, swap("Kadai Paneer"))
    assert text_of(chat).startswith("Less spicy than Kadai Paneer")


def test_nothing_is_less_spicy(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    put(chat, D0451=1)  # Veg Hakka Noodles, Spice 1, in R019
    ask(chat, play, "something less spicy", look(spice_max=0))  # it never says "swap"
    assert text_of(chat) == f"Nothing less spicy here fits your food rules. {ASK_ELSEWHERE}"
    assert buttons(chat) == ["Keep it", "Look at another restaurant"]
    assert cart(chat) == {"D0451": 1} and shown(chat) == []
    ask(chat, play, "keep it")  # typed or tapped: no AI
    assert text_of(chat) == (
        "OK, your cart stays as it is.\nHere is your order. "
        "Shall I order 1 Veg Hakka Noodles from Royal Co 19 for ₹286?"
    )


def test_another_restaurant_only_after_two_yeses(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    put(chat, D0451=2)
    ask(chat, play, "something less spicy", swap("it"))
    ask(chat, play, "Look at another restaurant")
    first = shown(chat)[0]
    with transaction() as db:
        assert db.get_one(Dish, first).spice_level == 0
    # The AI clears the cart at once. Our code asks first.
    ask(chat, play, "the first one", [add(first, replace_cart=True)], "Clear your cart first?")
    assert cart(chat) == {"D0451": 2}
    assert text_of(chat) == "Clear your cart first?"
    ask(chat, play, "yes", [add(first, replace_cart=True)])
    assert cart(chat) == {first: 2}  # the number of the old dish is kept
    assert count_orders(chat) == 0


def test_clearing_the_cart_when_they_said_so(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0451=2)
    text = "clear my cart and give me the Mysore masala dosa"
    ask(chat, play, text, [add(DOSA, replace_cart=True)])
    assert cart(chat) == {DOSA: 1}


def test_a_dish_that_has_no_spice_at_all(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0606=1)  # Jeera Rice, Spice 0
    ask(chat, play, "swap it for something less spicy", swap("it"))
    assert text_of(chat) == (
        "Jeera Rice is Spice 0 already, so nothing is less spicy. It stays in your cart."
    )
    assert cart(chat) == {"D0606": 1}


def test_a_limit_from_before_still_counts(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "something under 300", look(max_price=300))
    swap_paneer(chat, play)
    with transaction() as db:
        dishes = [db.get_one(Dish, one) for one in shown(chat)]
    assert dishes and all(one.price <= 300 and one.spice_level < 4 for one in dishes)
    assert all(one.restaurant_id == "R025" for one in dishes)


def test_nothing_within_the_limits_says_so(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "something under 250", look(max_price=250))
    swap_paneer(chat, play)
    assert text_of(chat) == (
        f"Nothing less spicy here fits your food rules and your limits. {ASK_ELSEWHERE}"
    )


def test_something_cheaper_and_something_spicier(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0605=1)  # Dal Makhani, 341 rupees, Spice 1
    ask(chat, play, "swap the dal for something cheaper", swap("dal", max_price=500))
    assert text_of(chat).startswith("Cheaper than Dal Makhani, also from Dosa Co 25:")
    with transaction() as db:
        assert all(db.get_one(Dish, one).price < 341 for one in shown(chat))
    assert len(shown(chat)) == 3
    ask(chat, play, "swap the dal for something spicier", swap("dal"))
    with transaction() as db:
        assert all(db.get_one(Dish, one).spice_level > 1 for one in shown(chat))
    assert text_of(chat).startswith("Spicier than Dal Makhani")


def test_the_price_of_a_cheaper_swap_is_no_wish_for_later(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0605=1)
    ask(chat, play, "swap the dal for something cheaper", swap("dal"))
    assert last_search(chat) is None


def test_the_new_dish_is_named_and_has_versions(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "swap the paneer for dal makhani", swap(query="dal makhani"))
    assert set(shown(chat)) == {"D0605", "D0608", "D0622"}
    assert "Dosa Co 25 has more than one version:" in text_of(chat)
    assert cart(chat) == {PANEER: 2}
    ask(chat, play, "the first one", [add(first := shown(chat)[0])])
    assert cart(chat) == {first: 2}


def test_the_new_dish_is_named_and_is_the_only_one(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "something under 300", look(max_price=300))
    calls = swap(query="dal makhani"), [add("D0608")]  # no question between them
    ask(chat, play, "swap the paneer for dal makhani", *calls)
    assert cart(chat) == {"D0608": 2}
    assert text_of(chat).startswith("I swapped Kadai Paneer for Dal Makhani.\n")


def test_the_new_dish_is_not_on_this_menu(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "swap the paneer for a masala dosa", swap(query="masala dosa"))
    assert text_of(chat) == f"Dosa Co 25 doesn't have that dish. {ASK_ELSEWHERE}"
    assert cart(chat) == {PANEER: 2}


def test_the_new_dish_has_an_allergen(server, play):
    chat = open_chat(server, allergies=["tree_nut"])
    put(chat, D0001=1)
    text = "swap the dosa for rava upma"
    ask(chat, play, text, swap("dosa", query="rava upma"))
    assert text_of(chat).startswith("Rava Upma has tree nut, so I can't offer it.")
    assert cart(chat) == {DOSA: 1}
    # The AI tries it directly.
    ask(chat, play, text, [add("D0003", replaces_dish_id=DOSA)])
    assert "Rava Upma has tree nut, so I can't offer it." in text_of(chat)
    assert cart(chat) == {DOSA: 1} and chat.last()["preview_id"] is None


def test_a_dish_that_is_not_in_the_cart(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "swap the biryani for something less spicy", swap("biryani"))
    assert text_of(chat) == (
        "There is no biryani in your cart. You have 2 Kadai Paneer. Shall I swap that?"
    )
    assert buttons(chat) == ["Kadai Paneer"]
    ask(chat, play, "Kadai Paneer")
    assert shown(chat) == ["D0621", "D0609", "D0605"]


def test_nothing_to_swap(server, play):
    chat = open_chat(server)
    ask(chat, play, "swap the paneer for something less spicy", swap())
    assert text_of(chat) == (
        "Your cart is empty, so there is nothing to swap. What would you like?"
    )
    assert "Mild" in buttons(chat)


# Without a word such as "swap" it is a wish, also when the AI says "swap_out".
@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("not too spicy, not sweet, under 250", look(spice_max=3, max_price=250)),
        ("something less spicy", look(spice_max=2)),
        ("something cheaper please", look(prefer="cheapest")),
        ("paneer nahi chahiye, kuch aur dikhao", swap("paneer", last="more")),
        ("no rice today, show me something else", swap("rice", last="more", cuisine="Chinese")),
    ],
)
def test_a_wish_with_an_empty_cart_is_no_swap(server, play, text, sent):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, text, sent)
    assert "swap" not in text_of(chat) and "badal" not in text_of(chat)
    assert shown(chat)


def test_no_paneer_shows_no_paneer(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, "paneer nahi chahiye, kuch aur dikhao", swap("paneer", last="more"))
    with transaction() as db:
        dishes = [db.get_one(Dish, one) for one in shown(chat)]
        assert len(dishes) == 3
        assert not any("Paneer" in one.name or "dairy" in one.allergens for one in dishes)


# A real AI sent the food that they refused as the dish that they want.
def test_the_refused_food_is_not_what_they_asked_for(server, play):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    sent = swap("paneer", query="paneer")
    ask(chat, play, "paneer nahi chahiye, kuch aur dikhao", sent)
    assert text_of(chat).startswith("Yeh 3 dishes")
    assert len(shown(chat)) == 3 and "query" not in last_search(chat)


@pytest.mark.parametrize("sent", [{}, {"query": "paneer"}])
def test_no_paneer_after_a_list_of_paneer_dishes(server, play, sent):
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    ask(chat, play, "something with paneer", look(query="paneer"))
    assert shown(chat)
    ask(chat, play, "no paneer, show me something else", look(last="more", **sent))
    assert "can't offer" not in text_of(chat) and "query" not in last_search(chat)
    with transaction() as db:
        names = [db.get_one(Dish, one).name for one in shown(chat)]
    assert len(names) == 3 and not any("Paneer" in name for name in names)


def test_no_dish_is_swapped_for_one_that_is_not_in_the_cart(server, play):
    """The AI says "swap_out", and the person never did. The dosa has nothing to do with it."""
    chat = open_chat(server, diet="veg", allergies=["peanut"])
    put(chat, D0001=1)
    ask(chat, play, "paneer nahi chahiye, kuch aur dikhao", swap("paneer", last="more"))
    assert len(shown(chat)) == 3 and cart(chat) == {DOSA: 1}


def test_in_other_words_a_dish_in_the_cart_is_still_swapped(paneer_chat, play):
    ask(paneer_chat, play, "paneer nahi chahiye, kuch aur dikhao", swap("paneer"))
    assert text_of(paneer_chat).startswith("Kadai Paneer ki jagah")


def test_the_ai_cannot_choose_the_new_dish(paneer_chat, play):
    chat = paneer_chat
    text = "swap the paneer for something less spicy"
    direct = [add("D0605", replaces_dish_id=PANEER)]
    ask(chat, play, text, direct, swap())
    assert cart(chat) == {PANEER: 2} and len(shown(chat)) == 3
    # Neither a dish that was on the screen before, nor a pick right after the search.
    ask(chat, play, text, [*swap(), *direct], "Which one?")
    assert cart(chat) == {PANEER: 2}
    ask(chat, play, "the cheaper one of them", direct)  # two cost the same, so we ask
    assert cart(chat) == {PANEER: 2} and len(shown(chat)) == 2
    ask(chat, play, "the dal makhani")  # this is a pick, and needs no AI
    assert cart(chat) == {"D0605": 2}


def test_the_ai_cannot_choose_among_dishes_that_were_never_shown(paneer_chat, play):
    chat = paneer_chat
    direct = [add("D0605", replaces_dish_id=PANEER)]
    ask(chat, play, "something less spicy instead", direct, "Which one?")
    assert cart(chat) == {PANEER: 2}


def test_not_these_and_cheaper_go_on_with_the_swap(paneer_chat, play):
    chat = paneer_chat
    swap_paneer(chat, play)
    seen = shown(chat)
    ask(chat, play, "Not these")  # a tap
    assert shown(chat) and not set(shown(chat)) & set(seen)
    ask(chat, play, "the first one", [add(first := shown(chat)[0])])
    assert cart(chat) == {first: 2}

    chat.browser.post("/api/cart/clear")
    put(chat, D0601=2)
    swap_paneer(chat, play)
    ask(chat, play, "cheaper", look(last="change", max_price=340))
    with transaction() as db:
        dishes = [db.get_one(Dish, one) for one in shown(chat)]
    assert all(one.price <= 340 and one.spice_level < 4 for one in dishes)
    ask(chat, play, "the first one", [add(first := shown(chat)[0])])
    assert cart(chat) == {first: 2}


def test_a_new_wish_ends_the_swap(paneer_chat, play):
    chat = paneer_chat
    swap_paneer(chat, play)
    ask(chat, play, "jeera rice", look(query="jeera rice", restaurant_name="Dosa Co 25"))
    ask(chat, play, "the first one too", [add(first := shown(chat)[0])])
    assert cart(chat) == {PANEER: 2, first: 1}  # it was added, nothing was replaced


def test_less_spicy_after_a_list_is_about_the_list(paneer_chat, play):
    chat = paneer_chat
    ask(chat, play, "something spicy", look(spice_min=4))
    ask(chat, play, "less spicy", look(last="change", spice_max=3))
    assert text_of(chat).startswith("Here are 3 dishes that fit")
    assert last_search(chat) == {"spice_max": 3}


def test_less_spicy_after_adding_a_dish_is_about_that_dish(server, play):
    chat = open_chat(server, diet="veg")
    put(chat, D0606=1)
    with only_version(PANEER):
        ask(chat, play, "and the kadai paneer", [add(PANEER)])
    ask(chat, play, "hmm, something less spicy", look(last="change", spice_max=2))
    assert text_of(chat).startswith("Less spicy than Kadai Paneer")


def test_the_dish_was_removed_on_the_cart_page_meanwhile(paneer_chat, play):
    chat = paneer_chat
    swap_paneer(chat, play)
    chat.browser.post("/api/cart/clear")
    ask(chat, play, "the last one", [add("D0605")], [add("D0605")])
    assert cart(chat) == {"D0605": 1}


def test_other_ai_apps_do_not_see_swap_out(server, paneer_chat, play):
    ai = ask(paneer_chat, play, "hello", "Hello!")
    assert "swap_out" in str(ai.schemas["search_restaurants"])
    key = paneer_chat.browser.post("/api/keys").json()["key"]
    tools = Assistant(server, key).send("tools/list").json()["result"]["tools"]
    assert "swap_out" not in str(tools)
