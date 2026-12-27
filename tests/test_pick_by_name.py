"""They name a dish from the list that Genie just showed. It is that one, from that restaurant.

Seen on the live site: "something spicy" gave three dishes, and "masala dosa kar do" searched all
dosas again. The fake AI here does just that: it searches. Our code must not follow it.
"""

import pytest

from app.db.models import Dish, Restaurant
from app.db.session import transaction
from app.policy.in_hinglish import say_in
from app.services.chat import open_chat as open_saved_chat
from app.services.chat_state import ShownDish, read_state, save_state
from tests.helpers import FakeAI, only_version, open_chat, user_id_of
from tests.test_cart_changes import cart, put
from tests.test_chat import count_orders
from tests.test_chat_pages import shown_page
from tests.test_menu_chat import send
from tests.test_voice import HOME, aloud, order_on_screen
from tests.test_waiter import ask, buttons, look, shown, text_of

# Hyderabad has many masala dosas, so a new search would show other ones too.
CITY = "Hyderabad"


def ids_of(name: str, count: int = 1) -> list[str]:
    """Dishes that can be ordered, each from another restaurant."""
    with transaction() as db:
        rows = (
            db.query(Dish.id, Dish.restaurant_id)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.city == CITY, Restaurant.is_open, Dish.available)
            .filter(Dish.name.startswith(name))
            .order_by(Dish.id)
        )
        by_place = {place: dish_id for dish_id, place in reversed(rows.all())}
    return sorted(by_place.values())[:count]


def place_of(dish_id: str) -> str:
    with transaction() as db:
        return db.get_one(Restaurant, db.get_one(Dish, dish_id).restaurant_id).name


def put_on_the_list(chat, *dish_ids: str) -> None:
    """As if Genie had just shown these."""
    with transaction() as db:
        saved = open_saved_chat(db, user_id_of(chat.browser))
        state = read_state(saved)
        state.results = []
        for dish_id in dish_ids:
            dish = db.get_one(Dish, dish_id)
            place = db.get_one(Restaurant, dish.restaurant_id)
            state.results.append(
                ShownDish(
                    dish_id=dish.id,
                    name=dish.name,
                    price=dish.price,
                    restaurant_id=place.id,
                    restaurant_name=place.name,
                    spice_level=dish.spice_level,
                )
            )
        save_state(db, saved, state)


@pytest.fixture
def chat(server):
    return open_chat(server, diet="nonveg", city=CITY)


@pytest.fixture
def three(chat):
    """A biryani, a masala dosa and a Mysore masala dosa."""
    ids = [ids_of("Veg Dum Biryani")[0], ids_of("Masala Dosa", 2)[1], ids_of("Mysore Masala")[0]]
    put_on_the_list(chat, *ids)
    return ids


SEARCH = look(query="dosa")


def test_as_on_the_live_site(server, play):
    """A real list: "something spicy" and "show more", until a masala dosa is on it."""
    chat = open_chat(server, diet="veg", allergies=["peanut"], city=CITY, budget=500)
    ask(chat, play, "something spicy", look(spice_min=4))
    for _ in range(4):
        found = [line for line in text_of(chat).split("\n") if ". Masala Dosa" in line]
        if found:
            break
        ask(chat, play, "show more", look(last="more"))
    dosa = shown(chat)[int(found[0][0]) - 1]
    play(FakeAI(SEARCH))
    chat.say("masala dosa kar do")
    assert cart(chat) == {dosa: 1} and chat.last()["preview_id"]
    assert place_of(dosa) in text_of(chat) and count_orders(chat) == 0


@pytest.mark.parametrize("how", ["typed", "spoken"])
@pytest.mark.parametrize(
    "text",
    [
        "masala dosa",
        "the masala dosa please",
        "I'll have the masala dosa",
        "can I get the masala dosa?",
        "add masala dosa to my cart",
        "order the masala dosa",
        "masala dosa kar do",
        "masala dosa order kar do",
        "masala dosa order kar 2",  # as a microphone can write it
        "mujhe masala dosa chahiye",
        "wo masala dosa wala mangwa do",
        "masla dosa bhej do",
        "मसाला डोसा कर दो",
        "मसाला डोसा ऑर्डर कर दीजिए",
        "मुझे मसाला डोसा चाहिए",
        "वो मसाला डोसा वाला मंगवा दो",
        "आई वांट मसाला डोसा",
    ],
)
def test_the_named_one_goes_on_to_the_total(chat, three, play, text, how):
    play(FakeAI(SEARCH))
    send(chat, text, how)
    assert cart(chat) == {three[1]: 1}
    assert chat.last()["preview_id"] and place_of(three[1]) in text_of(chat)
    assert count_orders(chat) == 0


@pytest.mark.parametrize("text", ["dosa kar do", "the dosa please", "डोसा कर दो"])
def test_two_fit_so_we_ask_between_those_two(chat, three, play, text):
    play(FakeAI(SEARCH))
    chat.say(text)
    assert cart(chat) == {} and shown(chat) == three[1:]
    assert not chat.last()["preview_id"]
    names = text_of(chat).split("\n")
    assert sum(line[:2] in ("1.", "2.", "3.") for line in names) == 2
    ask(chat, play, "mysore masala dosa kar do")  # and now it is clear, without an AI
    assert cart(chat) == {three[2]: 1} and count_orders(chat) == 0


def test_the_number_waits_for_the_answer(chat, three, play):
    ask(chat, play, "do dosa kar do")
    assert shown(chat) == three[1:] and cart(chat) == {}
    ask(chat, play, "masala dosa")
    assert cart(chat) == {three[1]: 2}


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("do masala dosa kar do", 2),
        ("masala dosa do", 1),
        ("two masala dosas please", 2),
        ("masala dosa x3", 3),
        ("chaar masala dosa bhej do", 4),
        ("दो मसाला डोसा कर दो", 2),
    ],
)
def test_how_many(chat, three, play, text, number):
    ask(chat, play, text)
    assert cart(chat) == {three[1]: number}


def test_an_exact_name_wins(chat, three, play):
    """The list has a Mysore one too, before it."""
    put_on_the_list(chat, three[2], three[1])
    ask(chat, play, "masala dosa kar do")
    assert cart(chat) == {three[1]: 1}


def test_the_same_dish_from_two_restaurants(chat, play):
    two = ids_of("Masala Dosa", 3)[1:]
    put_on_the_list(chat, *ids_of("Medu Vada"), *two)
    ask(chat, play, "masala dosa kar do")
    assert shown(chat) == two and cart(chat) == {}
    ask(chat, play, f"masala dosa from {place_of(two[1])}")
    assert cart(chat) == {two[1]: 1}


def test_its_own_restaurant_or_price_beside_the_name(chat, three, play):
    with transaction() as db:
        price = db.get_one(Dish, three[1]).price
    ask(chat, play, f"{place_of(three[1])} wala masala dosa, ₹{price}, kar do")
    assert cart(chat) == {three[1]: 1}


def test_the_ai_cannot_take_it_from_another_restaurant(chat, three, play):
    """An AI added the dosa of a restaurant that was not on the list."""
    other = ids_of("Masala Dosa", 1)[0]
    assert place_of(other) != place_of(three[1])
    play(FakeAI([("add_to_cart", {"dish_id": other, "order_complete": True})], "Which one?"))
    with only_version(other):  # so its name alone would be enough
        chat.say("masala dosa final karte hain yaar, bahut bhookh lagi hai")
    assert cart(chat) == {three[1]: 1} and count_orders(chat) == 0


# Not on the list, another restaurant, or other options: the AI searches as before


@pytest.mark.parametrize(
    "text",
    [
        "gulab jamun kar do",
        "show me other masala dosas",
        "aur masala dosa dikhao",
        "kisi aur restaurant ka masala dosa",
        "और मसाला डोसा दिखाओ",
        "masala dosa under 200",
        "a cheaper masala dosa",
        "masala dosa from Biryani Hub",
        "large masala dosa from another place",
        "do you have masala dosa?",
        "not the masala dosa",
        "masala dosa nahi chahiye",
        "masala dosa from Chennai",
        "something with paneer",
    ],
)
def test_the_ai_still_searches(chat, three, play, text):
    ai = play(FakeAI(look(query="medu vada"), "Here you are."))
    chat.say(text)
    assert len(ai.requests) >= 1 and cart(chat) == {}
    assert "dish that they named" not in str(ai.requests) and shown(chat) != three
    assert "the person names dish" not in str(ai.requests[0])


def test_another_size_than_the_one_on_the_list(chat, play):
    with transaction() as db:
        rows = db.query(Dish.id).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        rows = rows.filter(Restaurant.city == CITY, Restaurant.is_open, Dish.available)
        regular = rows.filter(Dish.name == "Masala Dosa (Regular)").first().id
    put_on_the_list(chat, regular)
    ask(chat, play, "large masala dosa", look(query="masala dosa"))
    assert cart(chat) == {}


# With other words in the message the AI reads it, and can't search for that dish again


def test_an_ai_that_searches_is_told_which_dish_it_is(chat, three, play):
    words = "masala dosa final karte hain yaar, bahut bhookh lagi hai"
    add = [("add_to_cart", {"dish_id": three[1], "order_complete": True})]
    ai = play(FakeAI(SEARCH, add))
    chat.say(words)
    assert ai.script == [] and "names dish 2" in str(ai.requests[0])
    assert cart(chat) == {three[1]: 1} and chat.last()["preview_id"]
    assert count_orders(chat) == 0


def test_the_other_dish_can_still_be_searched(chat, three, play):
    ai = play(FakeAI(look(query="medu vada"), "Here you are."))
    chat.say("masala dosa and a medu vada")
    assert any("Medu Vada" in line for line in text_of(chat).split("\n")), ai.script


# The cart, a swap, and the rules


def test_a_dish_of_another_restaurant_asks_first(chat, three, play):
    put(chat, **{three[0]: 1})
    ask(chat, play, "do masala dosa kar do")
    assert cart(chat) == {three[0]: 1} and "Clear it and add this" in buttons(chat)
    ask(chat, play, "Clear it and add this")
    assert cart(chat) == {three[1]: 2} and count_orders(chat) == 0


def test_it_is_in_the_cart_already(chat, three, play):
    put(chat, **{three[1]: 2})
    ask(chat, play, "masala dosa order kar do")
    assert cart(chat) == {three[1]: 2} and chat.last()["preview_id"]
    assert count_orders(chat) == 0


def test_the_new_dish_of_a_swap(chat, three, play):
    """The dishes were offered in the place of one in the cart. It goes, and its number stays."""
    with transaction() as db:
        place = db.get_one(Dish, three[1]).restaurant_id
        other = db.query(Dish.id).filter(
            Dish.restaurant_id == place, Dish.available, Dish.name.not_like("%Dosa%")
        )
        first = other.add_columns(Dish.name).order_by(Dish.id).first()
        old, old_name = first.id, first.name
    put(chat, **{old: 2})
    ask(chat, play, "swap it for a dosa", look(query="dosa", swap_out="it"))
    dosa = next(one for one in shown(chat) if place_of(one) == place_of(three[1]))
    put_on_the_list(chat, dosa)
    with transaction() as db:
        name = db.get_one(Dish, dosa).name.partition(" (")[0]
    ask(chat, play, f"{name} kar do")
    assert cart(chat) == {dosa: 2} and f"{old_name} ki jagah" in text_of(chat)


def test_a_dish_that_is_against_a_new_allergy(chat, three, play):
    """The rule is checked again, also for a dish that was on the list."""
    with transaction() as db:
        rows = db.query(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        rows = rows.filter(Restaurant.city == CITY, Restaurant.is_open, Dish.available)
        paneer = next(
            one.id for one in rows if "dairy" in one.allergens and "Paneer Biryani" in one.name
        )
    put_on_the_list(chat, paneer)
    play(FakeAI("OK."))
    chat.say("I'm allergic to milk")
    put_on_the_list(chat, paneer)
    play(FakeAI([("add_to_cart", {"dish_id": paneer, "order_complete": True})], "Sorry."))
    chat.say("paneer biryani kar do")
    assert cart(chat) == {} and count_orders(chat) == 0


# Only a yes to the shown total places the order


def test_the_name_is_never_a_yes(chat, three, play):
    for text in ("masala dosa kar do", "masala dosa order kar do", "confirm masala dosa"):
        ask(chat, play, text)
        assert count_orders(chat) == 0 and cart(chat) == {three[1]: 1}
    ask(chat, play, "yes")
    assert count_orders(chat) == 1


# A short name: only the Mysore one is on the list


@pytest.fixture
def one_dosa(chat, three):
    put_on_the_list(chat, three[0], three[2])
    return three[2]


def order_words(dish_id: str) -> str:
    with transaction() as db:
        dish = db.get_one(Dish, dish_id)
        name, price = dish.name, dish.price
    return f"{name} from {place_of(dish_id)}, total ₹{price}. Shall I order it?"


@pytest.mark.parametrize("how", ["typed", "spoken"])
@pytest.mark.parametrize(
    "text",
    [
        "masala dosa",
        "I'll have the masala dosa",
        "no, the masala dosa please",
        "masala dosa kar do",
        "mujhe dosa chahiye",
        "मसाला डोसा कर दो",
        "मुझे डोसा चाहिए",
    ],
)
def test_the_short_name_takes_the_only_one(chat, one_dosa, play, text, how):
    play(FakeAI(SEARCH))
    send(chat, text, how)
    assert cart(chat) == {one_dosa: 1} and count_orders(chat) == 0
    assert chat.last()["preview_id"]
    assert say_in(chat.page()["language"], order_words(one_dosa)) == text_of(chat)


def test_the_words_of_the_answer(chat, one_dosa, play):
    ask(chat, play, "the masala dosa please")
    assert text_of(chat) == order_words(one_dosa)
    ask(chat, play, "yes")
    assert count_orders(chat) == 1


def test_two_of_it(chat, one_dosa, play):
    ask(chat, play, "two masala dosas please")
    words = order_words(one_dosa).replace("order it", "order them")
    price = int(words.split("₹")[1].split(".")[0])
    assert text_of(chat) == f"2 {words.replace(str(price), str(2 * price))}"


def test_the_ai_takes_a_real_masala_dosa_from_elsewhere(chat, one_dosa, three, play):
    """The message has more words, so the AI reads it. It is still the one on the list."""
    add = [("add_to_cart", {"dish_id": three[1], "order_complete": True})]
    ask(chat, play, "masala dosa final karte hain yaar, bahut bhookh lagi hai", add)
    assert cart(chat) == {one_dosa: 1} and count_orders(chat) == 0


def test_the_ai_adds_the_one_on_the_list(chat, one_dosa, play):
    add = [("add_to_cart", {"dish_id": one_dosa, "order_complete": True})]
    ask(chat, play, "masala dosa final karte hain yaar, bahut bhookh lagi hai", add)
    assert cart(chat) == {one_dosa: 1} and chat.last()["preview_id"]


@pytest.mark.parametrize("text", ["normal masala dosa kar do", "सादा मसाला डोसा कर दो"])
def test_the_normal_one_is_searched(chat, one_dosa, play, text):
    ask(chat, play, text, look(query="masala dosa"))
    assert cart(chat) == {} and one_dosa not in shown(chat) and shown(chat)


@pytest.mark.parametrize("how", ["typed", "spoken"])
@pytest.mark.parametrize(
    "text",
    [
        "no, the normal one",
        "the plain one please",
        "no, not the mysore one",
        "no, the normal masala dosa",
        "nahi, normal wala",
        "sada wala chahiye",
        "नहीं, नॉर्मल वाला",
        "नहीं सादा मसाला डोसा",
    ],
)
def test_after_the_total_the_normal_one_is_searched(chat, one_dosa, play, text, how):
    ask(chat, play, "masala dosa kar do")
    play(FakeAI())  # no AI is needed
    send(chat, text, how)
    dishes = shown(chat)
    with transaction() as db:
        found = [db.get_one(Dish, one).name for one in dishes]
    assert found and all(name.startswith("Masala Dosa") for name in found)
    assert cart(chat) == {one_dosa: 1} and not chat.last()["preview_id"]
    assert count_orders(chat) == 0


def test_the_normal_one_takes_the_place_of_the_other(chat, one_dosa, play):
    """Not both. From another restaurant it needs the usual yes to clear the cart."""
    ask(chat, play, "do masala dosa kar do")
    ask(chat, play, "no, the normal one")
    first = shown(chat)[0]
    ask(chat, play, f"masala dosa from {place_of(first)}")
    if "Clear it and add this" in buttons(chat):
        ask(chat, play, "Clear it and add this")
    assert cart(chat) == {first: 2} and count_orders(chat) == 0


def test_more_of_the_normal_ones(chat, one_dosa, play):
    ask(chat, play, "masala dosa kar do")
    ask(chat, play, "no, the normal one")
    before = shown(chat)
    assert "Show more" in buttons(chat)
    ask(chat, play, "Show more")
    assert shown(chat) and not {*shown(chat)} & {*before}


def test_the_full_name_and_then_the_normal_one(chat, one_dosa, play):
    ask(chat, play, "mysore masala dosa kar do")
    ask(chat, play, "no, the normal one")
    with transaction() as db:
        assert db.get_one(Dish, shown(chat)[0]).name.startswith("Masala Dosa")


def test_above_the_budget_the_order_is_named_too(server, three, play):
    chat = open_chat(server, diet="nonveg", city=CITY, budget=50)
    put_on_the_list(chat, three[0], three[2])
    ask(chat, play, "masala dosa kar do")
    ask_words = text_of(chat)
    assert place_of(three[2]) in ask_words and "Mysore Masala Dosa" in ask_words
    assert "₹50" in ask_words and count_orders(chat) == 0


def test_what_is_read_aloud(server, three, play):
    chat = open_chat(server, diet="nonveg", city=CITY, address_text=HOME)
    put_on_the_list(chat, three[0], three[2])
    ask(chat, play, "the masala dosa please")
    order = order_on_screen(chat)
    total, place = order["preview"]["total"], place_of(three[2])
    assert aloud(chat, order=order) == (
        f"Mysore Masala Dosa from {place}, total {total} rupees. Shall I order it? "
        "Tap the button to place the order."
    )
    assert shown_page(chat)["orderLine"] == text_of(chat)
    # The number was changed on the page: the old total is not read any more.
    order["preview"]["total"] = 2 * total
    order["preview"]["items"][0]["quantity"] = 2
    assert aloud(chat, order=order) == (
        f"2 Mysore Masala Dosa. The total is {2 * total} rupees. Tap the button to place the order."
    )
