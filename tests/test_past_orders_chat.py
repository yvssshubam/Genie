"""Past orders in Genie's chat: "my usual", "the same as last time" and "what should I eat?".

Our own code answers all of these. The fake AI here has nothing to say, so a test fails as soon as
one is asked.
"""

from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import select

from app.db.models import Dish, Order, Profile, Restaurant
from app.db.session import transaction
from app.policy.in_hinglish import still_english
from app.policy.location import CITY_POINTS
from app.policy.safety import base_name
from app.services.cart import add_to_cart
from app.services.orders import place_order
from app.services.previews import preview_order
from tests.helpers import FakeAI, changed, new_browser, open_chat, set_up, user_id_of
from tests.test_chat_pages import shown_page
from tests.test_voice import aloud
from tests.test_waiter import buttons, cart_of, look, shown, text_of

# In Bengaluru
DOSA = "D2118"  # Masala Dosa (Large), Sweet Corner 85
KADAI_PANEER = "D1815"  # (Regular), Tadka Cafe 73
NOODLES = "D0472"
MYSORE, VADA = "D0001", "D0006"  # both at Chaat Hub 1
YES = "Yes, add it"


def had(chat, *dishes, days_ago=1, delivered=True) -> None:
    """One past order. A dish is an id, or an id with its number."""
    user_id = user_id_of(chat.browser)
    with transaction() as db:
        for dish in dishes:
            dish_id, number = dish if isinstance(dish, tuple) else (dish, 1)
            add_to_cart(db, user_id, dish_id, number)
        preview = preview_order(db, user_id, "contract")
        placed = place_order(db, user_id, preview.confirmation_id, "contract")
        if delivered:
            db.get(Order, UUID(placed.order_id)).placed_at -= timedelta(days=days_ago)


def say(chat, play, text, how="typed") -> str:
    """A message that no AI may read."""
    ai = play(FakeAI())
    body = {"conversation_id": chat.id, "text": text, "how": how}
    assert chat.browser.post("/api/chat", json=body).status_code == 200
    assert ai.requests == []
    return text_of(chat)


def facts(dish_id) -> tuple[str, str, int]:
    with transaction() as db:
        dish = db.get_one(Dish, dish_id)
        return dish.name, db.get_one(Restaurant, dish.restaurant_id).name, dish.price


def with_peanut() -> str:
    """A dish with peanut that a person without allergies can order in Bengaluru."""
    with transaction() as db:
        query = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        query = query.where(Restaurant.city == "Bengaluru", Restaurant.is_open, Dish.available)
        rows = db.scalars(query.where(Dish.veg_type == "veg").order_by(Dish.id))
        return next(one.id for one in rows if "peanut" in one.allergens)


# One usual


@pytest.mark.parametrize("text", ["my usual", "Order my usual, please!"])
def test_one_usual_is_named_with_restaurant_and_price_and_waits_for_a_yes(server, play, text):
    chat = open_chat(server, allergies=["peanut"])
    had(chat, DOSA, days_ago=5)
    had(chat, DOSA, days_ago=2)
    words = say(chat, play, text)
    name, place, price = facts(DOSA)
    assert words.startswith(f"Your usual is {name} from {place}, ₹{price}.")
    assert words.endswith("Shall I add it to your cart?")
    assert "No listed peanut." in words
    assert shown(chat) == [DOSA] and buttons(chat) == [YES, "Not these"]
    assert cart_of(chat) == [] and chat.last()["preview_id"] is None


@pytest.mark.parametrize("answer", ["yes", "haan", "add it", YES])
def test_the_yes_adds_it_and_shows_the_order_but_places_nothing(server, play, answer):
    chat = open_chat(server)
    had(chat, DOSA, days_ago=5)
    had(chat, DOSA, days_ago=2)
    say(chat, play, "my usual")
    words = say(chat, play, answer)
    name, place, price = facts(DOSA)
    assert words.endswith(f"Shall I order 1 {name} from {place} for ₹{price}?")
    assert cart_of(chat) == [DOSA] and chat.orders() == []
    say(chat, play, "yes")
    assert len(chat.orders()) == 1


def test_a_spoken_yes_adds_it_but_never_orders(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    say(chat, play, "same as last time", how="spoken")
    say(chat, play, "yes", how="spoken")
    assert cart_of(chat) == [DOSA]
    assert "please tap the button" in say(chat, play, "yes", how="spoken")
    assert chat.orders() == []


def test_a_no_or_another_wish_adds_nothing(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    say(chat, play, "same as last time")
    say(chat, play, "Not these", how="tapped")
    assert DOSA not in shown(chat) and len(shown(chat)) == 3
    assert cart_of(chat) == [] and YES not in buttons(chat)


def test_an_old_yes_means_nothing_later(server, play):
    """The button belongs to one message."""
    chat = open_chat(server)
    had(chat, DOSA)
    say(chat, play, "same as last time")
    say(chat, play, "write me a poem")
    say(chat, play, "where is my order?")
    ai = play(FakeAI("What would you like?"))
    chat.say("yes")
    assert len(ai.requests) == 1 and cart_of(chat) == []


def test_food_from_another_restaurant_needs_its_own_yes(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    chat.browser.post("/api/cart/add", json={"dish_id": KADAI_PANEER})
    say(chat, play, "same as last time")
    words = say(chat, play, "yes")
    assert words.endswith("from another restaurant. Clear it and add this dish instead?")
    assert cart_of(chat) == [KADAI_PANEER]
    assert buttons(chat) == ["Clear it and add this", "Keep it"]
    assert "Shall I order 1 Masala Dosa (Large)" in say(chat, play, "yes")
    assert cart_of(chat) == [DOSA]


def test_keeping_the_cart_instead(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    chat.browser.post("/api/cart/add", json={"dish_id": KADAI_PANEER})
    say(chat, play, "same as last time")
    say(chat, play, "yes")
    assert "your cart stays as it is" in say(chat, play, "Keep it", how="tapped")
    assert cart_of(chat) == [KADAI_PANEER]


def test_a_dish_that_was_sold_out_meanwhile_is_not_added(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    say(chat, play, "same as last time")
    with changed(Dish, DOSA, available=False):
        assert "not available" in say(chat, play, "yes")
    assert cart_of(chat) == []


# Several, only one, and none


def test_several_usuals_are_shown_and_we_ask_which(server, play):
    chat = open_chat(server)
    for days_ago in (9, 8, 7):
        had(chat, KADAI_PANEER, days_ago=days_ago)
    for days_ago in (5, 4):
        had(chat, DOSA, days_ago=days_ago)
    had(chat, NOODLES)
    words = say(chat, play, "my usual")
    assert words.startswith("These are your usuals:")
    assert words.endswith("Which one would you like?")
    assert shown(chat) == [KADAI_PANEER, DOSA]  # and not the dish of one order
    assert YES not in buttons(chat) and cart_of(chat) == []
    page = shown_page(chat)
    assert page["line"] == "These are your usuals. Which one would you like?"
    words = aloud(chat)
    assert words.startswith(base_name(facts(KADAI_PANEER)[0]) + ", ")
    assert words.endswith(" rupees. Which one would you like?") and "usual" not in words


def test_only_one_past_order_is_last_time_and_no_usual(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    words = say(chat, play, "my usual")
    name, place, price = facts(DOSA)
    assert words.startswith(f"Last time you had {name} from {place}. Today it costs ₹{price}.")
    assert "usual" not in words
    assert words.endswith("Shall I add it to your cart?")


@pytest.mark.parametrize(
    "text, why",
    [
        ("my usual", "so I don't know your usual."),
        ("same as last time", "so I can't repeat the last one."),
    ],
)
def test_without_past_orders_we_say_so_and_ask(server, play, text, why):
    chat = open_chat(server)
    words = say(chat, play, text)
    assert words.startswith(f"You have no delivered orders yet, {why} What sounds good:")
    assert words.count("?") == 1
    assert shown(chat) == [] and "Mild" in buttons(chat)
    page = shown_page(chat)
    assert page["question"].endswith("?") and why in page["line"]
    say(chat, play, "Mild", how="tapped")
    assert len(shown(chat)) == 3


def test_an_order_on_its_way_and_another_person_s_orders_don_t_count(server, play):
    other = open_chat(server)
    had(other, DOSA)
    chat = open_chat(server)
    had(chat, KADAI_PANEER, delivered=False)
    assert say(chat, play, "my usual").startswith("You have no delivered orders yet")
    assert shown(chat) == []


# The last order


def test_a_low_rating_is_said_and_nothing_more(server, play):
    """Not "only one place has this": we never looked for others."""
    chat = open_chat(server)
    had(chat, DOSA)
    with transaction() as db:
        place_id = db.get_one(Dish, DOSA).restaurant_id
    with changed(Restaurant, place_id, rating=2.5):
        words = say(chat, play, "same as last time")
    assert "Sweet Corner 85 is rated 2.5 out of 5" in words and "Only one place" not in words


def test_the_same_as_last_time_is_the_newest_order_and_not_the_usual(server, play):
    chat = open_chat(server)
    had(chat, DOSA, days_ago=9)
    had(chat, DOSA, days_ago=8)
    had(chat, NOODLES, days_ago=1)
    assert say(chat, play, "the same as last time").startswith(
        "Last time you had Veg Hakka Noodles"
    )
    assert shown(chat) == [NOODLES]


def test_the_number_of_the_last_order_is_kept(server, play):
    chat = open_chat(server)
    had(chat, (DOSA, 2))
    words = say(chat, play, "same as last time")
    name, place, price = facts(DOSA)
    assert words.startswith(f"Last time you had 2 {name} from {place}. Today one costs ₹{price}.")
    assert f"Shall I order 2 {name}" in say(chat, play, "yes")


def test_make_it_two_before_it_counts_for_the_yes(server, play):
    chat = open_chat(server)
    had(chat, DOSA, days_ago=5)
    had(chat, DOSA, days_ago=2)
    say(chat, play, "make it two")
    say(chat, play, "my usual")
    assert f"Shall I order 2 {facts(DOSA)[0]}" in say(chat, play, "yes")


def test_a_number_from_the_list_is_picked_as_always(server, play):
    chat = open_chat(server)
    had(chat, MYSORE, VADA)
    say(chat, play, "same as last time")
    call = {"dish_id": VADA, "quantity": 1, "order_complete": True}
    ai = play(FakeAI([("add_to_cart", call)]))
    chat.say("the second one")
    assert len(ai.requests) == 1 and cart_of(chat) == [VADA]
    assert "Shall I order 1 Medu Vada" in text_of(chat)


def test_a_last_order_with_two_dishes_shows_both(server, play):
    chat = open_chat(server)
    had(chat, MYSORE, VADA)
    words = say(chat, play, "same as last time")
    assert words.startswith("Last time you had these:")
    assert words.endswith("Which one would you like?")
    assert shown(chat) == [MYSORE, VADA]


# Every dish is checked again


def test_today_s_price_is_said(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    with changed(Dish, DOSA, price=999):
        words = say(chat, play, "same as last time")
        assert "Today it costs ₹999." in words
        assert "for ₹999?" in say(chat, play, "yes")


def test_a_new_food_rule_takes_the_usual_away_and_says_why(server, play):
    chat, dish_id = open_chat(server), with_peanut()
    had(chat, dish_id, days_ago=5)
    had(chat, dish_id, days_ago=2)
    name = base_name(facts(dish_id)[0])
    rules = {"name": "Asha", "diet": "veg", "allergies": ["peanut"]}
    assert chat.browser.put("/api/profile/food-rules", json=rules).status_code == 200
    words = say(chat, play, "my usual")
    assert words.startswith(f"Your usual is {name}. {name} has peanut")
    assert "so I can't offer it." in words
    offered_without(chat, "peanut", dish_id)


def test_an_allergy_in_the_same_message_counts_at_once(server, play):
    chat, dish_id = open_chat(server), with_peanut()
    had(chat, dish_id, days_ago=5)
    had(chat, dish_id, days_ago=2)
    words = say(chat, play, "my usual, no peanuts")
    assert "has peanut" in words and "Should I save it?" in words
    offered_without(chat, "peanut", dish_id)


def offered_without(chat, allergen, old_id) -> None:
    """Another dish is offered, and it passed the same checks."""
    offered = shown(chat)
    assert offered and old_id not in offered and cart_of(chat) == []
    with transaction() as db:
        assert all(allergen not in db.get_one(Dish, one).allergens for one in offered)


@pytest.mark.parametrize("model", [Restaurant, Dish])
def test_closed_or_sold_out_is_said_with_another_one(server, play, model):
    chat = open_chat(server)
    had(chat, DOSA, days_ago=5)
    had(chat, DOSA, days_ago=2)
    with transaction() as db:
        place_id = db.get_one(Dish, DOSA).restaurant_id
    change = {"is_open": False} if model is Restaurant else {"available": False}
    with changed(model, place_id if model is Restaurant else DOSA, **change):
        words = say(chat, play, "my usual")
        assert words.startswith("Your usual is Masala Dosa. ")
        why = (
            "Sweet Corner 85 is closed right now."
            if model is Restaurant
            else ("Masala Dosa from Sweet Corner 85 is not available right now.")
        )
        assert why in words
        [other] = shown(chat)
        assert other != DOSA and facts(other)[0].startswith("Masala Dosa")
        assert YES in buttons(chat)


def test_one_usual_is_gone_and_the_other_one_stays(server, play):
    chat = open_chat(server)
    for days_ago in (9, 8, 7):
        had(chat, KADAI_PANEER, days_ago=days_ago)
    for days_ago in (5, 4):
        had(chat, DOSA, days_ago=days_ago)
    with changed(Dish, KADAI_PANEER, available=False):
        words = say(chat, play, "my usual")
    assert "Kadai Paneer from Tadka Cafe 73 is not available right now." in words
    assert DOSA in shown(chat) and KADAI_PANEER not in shown(chat)
    assert "You could have one of these instead:" in words


def move(chat, city) -> None:
    with transaction() as db:
        profile = db.get_one(Profile, user_id_of(chat.browser))
        profile.city, profile.version = city, profile.version + 1
        profile.lat, profile.lng = CITY_POINTS[city]


def test_after_a_move_the_dish_comes_from_the_new_city(server, play):
    chat = open_chat(server)
    had(chat, DOSA, days_ago=5)
    had(chat, DOSA, days_ago=2)
    move(chat, "Pune")
    words = say(chat, play, "my usual")
    assert "You had Masala Dosa in Bengaluru, and you are in Pune now." in words
    assert "from a different restaurant:" in words
    assert shown(chat)
    with transaction() as db:
        for dish_id in shown(chat):
            place = db.get_one(Restaurant, db.get_one(Dish, dish_id).restaurant_id)
            assert place.city == "Pune"
    assert say(chat, play, "same as last time").startswith("You had Masala Dosa in Bengaluru, ")


# "What should I eat?"


def home(chat) -> dict:
    return chat.browser.get("/api/menu").json()["picks"]


@pytest.mark.parametrize("text", ["what should I eat?", "suggest something for me"])
def test_the_same_three_as_on_the_page_with_the_same_reason(server, play, text):
    browser = new_browser()
    assert browser.post("/api/demo").status_code == 201
    rules = {"allergies": ["peanut"], "budget": 500}
    assert set_up(browser, name="Priya", **rules).status_code == 201
    chat = type(open_chat(server))(server, browser)
    picks = home(chat)
    words = say(chat, play, text)
    assert len(picks["dishes"]) == 3
    offered = [dish["dish_id"] for dish in chat.page()["offered"]]
    assert offered == [dish["dish_id"] for dish in picks["dishes"]]
    assert words.startswith(f"You might like these. {picks['reason']}\n")
    assert "Which one would you like?" in words and "No listed peanut." in words
    assert cart_of(chat) == []
    assert shown_page(chat)["line"].startswith(f"You might like these. {picks['reason']}")


def test_a_named_meal_counts_and_not_the_clock(server, play, monkeypatch):
    chat = open_chat(server)
    had(chat, DOSA)
    for meal in ("breakfast", "dinner"):
        assert f"these. For {meal}, " in say(chat, play, f"what should I eat for {meal}?")


def test_without_past_orders_there_is_one_question(server, play):
    chat = open_chat(server)
    words = say(chat, play, "what should I eat?")
    assert words == (
        "What sounds good: something mild, spicy or sweet? You can add a price or time too."
    )
    assert shown(chat) == []
    say(chat, play, "what should I eat?")  # they don't know either: never ask twice
    assert len(shown(chat)) == 3


def test_what_this_chat_knows_still_counts(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    play(FakeAI(look(spice_max=2, max_price=250)))
    chat.say("something mild under 250")
    say(chat, play, "what should I eat?")
    assert 0 < len(shown(chat)) <= 3
    with transaction() as db:
        for dish in (db.get_one(Dish, one) for one in shown(chat)):
            assert dish.spice_level <= 2 and dish.price <= 250
    assert [tag["name"] for tag in chat.page()["wishes"]] == ["spice", "max_price"]


def test_an_allergy_beside_it_counts(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    words = say(chat, play, "what should I eat? no dairy")
    assert "No listed dairy." in words
    with transaction() as db:
        assert all("dairy" not in db.get_one(Dish, one).allergens for one in shown(chat))


# The AI, and what stays as it was


def test_the_ai_never_gets_to_invent_a_past_order(server, play):
    chat = open_chat(server)
    had(chat, DOSA)
    ai = play(FakeAI("What would you like to drink?"))
    chat.say("my usual and a coke")
    assert "You can't see their earlier orders" in ai.instructions
    ai = play(FakeAI(look()))
    chat.say("something nice")
    assert "earlier orders" not in ai.instructions


def test_something_nice_and_make_it_two_stay_as_they_were(server, play):
    chat = open_chat(server)
    had(chat, DOSA, days_ago=5)
    had(chat, DOSA, days_ago=2)
    ai = play(FakeAI(look()))
    chat.say("something nice")
    assert len(ai.requests) == 1 and shown(chat) == []
    assert text_of(chat).startswith("What sounds good: something mild, spicy or sweet?")
    assert say(chat, play, "make it two") == "Your cart is empty. What would you like two of?"


def test_it_also_works_when_no_ai_can_answer(server, play, monkeypatch):
    chat = open_chat(server)
    had(chat, DOSA)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    body = {"conversation_id": chat.id, "text": "same as last time", "how": "typed"}
    assert chat.browser.post("/api/chat", json=body).status_code == 200
    assert text_of(chat).startswith("Last time you had Masala Dosa")


# Hinglish


def test_everything_is_said_in_hinglish(server, play):
    chat, dish_id = open_chat(server), with_peanut()
    seen = [say(chat, play, "mera usual order kar do"), say(chat, play, "pichli baar wala")]
    had(chat, (DOSA, 2), days_ago=9)
    seen += [say(chat, play, "pichli baar wala"), say(chat, play, "aaj kya khaun?")]
    had(chat, DOSA, days_ago=8)
    seen += [say(chat, play, "mera usual order kar do")]
    assert seen[-1].startswith("Aapka usual hai Masala Dosa (Large), Sweet Corner 85 se, ₹")
    with changed(Dish, DOSA, available=False):
        seen += [say(chat, play, "mera usual")]
    had(chat, dish_id, days_ago=7)
    had(chat, dish_id, days_ago=6)
    seen += [say(chat, play, "mera usual"), say(chat, play, "mera usual, moongphali nahi")]
    had(chat, MYSORE, VADA)
    seen += [say(chat, play, "pichli baar wala")]
    move(chat, "Pune")
    seen += [say(chat, play, "mera usual")]
    chat.browser.post("/api/cart/add", json={"dish_id": shown(chat)[0]})
    english = (" your ", "You ", "Last time", "Which ", "Shall ")
    for words in seen:
        assert not any(word in words for word in english), words


def test_the_new_sentences_have_their_hinglish():
    from app.genie import past_orders

    names = {"name": "Masala Dosa", "place": "Sweet Corner 85", "n": 220}
    for sentence in past_orders.SENTENCES_HERE:
        assert still_english(sentence.format(**names, city="Pune")) == [], sentence
    for part in ("For breakfast", "For lunch", "For this evening", "For dinner", "For tonight"):
        for end in (
            "the best rated that fit your food rules.",
            "based on your last order and top ratings.",
            "based on your orders and top ratings.",
            "based on your South Indian order.",
            "based on your North Indian, Chinese and Desserts orders.",
        ):
            assert still_english(f"{part}, {end}") == []


def test_the_first_page_is_as_before(server, play):
    """The chat only reads what the page shows."""
    chat = open_chat(server)
    had(chat, DOSA)
    before = chat.browser.get("/api/menu").json()
    say(chat, play, "what should I eat?")
    after = chat.browser.get("/api/menu").json()
    assert (before["picks"], before["ordered"]) == (after["picks"], after["ordered"])
