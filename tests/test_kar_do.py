""" "Masala dosa order kar do" is one dosa. The "do" behind a verb is polite, and never a number.

The AI is a fake that sends a wrong number on purpose. Our code compares it with the person's words.
"""

import pytest

from tests.helpers import FakeAI, open_chat
from tests.test_cart_changes import cart, put
from tests.test_chat import DOSA, PREVIEW, VADA, add, count_orders
from tests.test_menu_chat import send
from tests.test_waiter import ask, look, shown, text_of

pytestmark = pytest.mark.usefixtures("one_version")

NAME = "mysore masala dosa"


@pytest.fixture
def chat(server):
    return open_chat(server, diet="nonveg")


@pytest.mark.parametrize("pick", ["pehla wala", "the first one", "पहला वाला"])
def test_after_a_list_it_is_still_one(chat, play, pick):
    """As on the live site: many restaurants have it, so the number comes with the choice."""
    ask(chat, play, "masala dosa order kar do", look(query="masala dosa"))
    first = shown(chat)[0]
    ask(chat, play, pick, [add(first, quantity=2)])
    assert cart(chat) == {first: 1}


def test_the_second_one_is_no_number(chat, play):
    ask(chat, play, "masala dosa order kar do", look(query="masala dosa"))
    second = shown(chat)[1]
    ask(chat, play, "doosra wala", [add(second, quantity=2)])
    assert cart(chat) == {second: 1}


@pytest.mark.parametrize("verb", "kar de bhej mangwa laga dila bhijwa".split())
@pytest.mark.parametrize("how", ["typed", "spoken"])
def test_do_after_a_verb_is_polite(chat, play, verb, how):
    play(FakeAI([add(quantity=2)]))
    send(chat, f"{NAME} {verb} do", how)
    assert cart(chat) == {DOSA: 1}


@pytest.mark.parametrize(
    "text",
    [
        f"{NAME} do",
        f"{NAME} add kar do",
        f"{NAME} order kar 2",  # as a microphone can write it
        f"order kar do {NAME}",
        "मैसूर मसाला डोसा ऑर्डर कर दो",
        "मैसूर मसाला डोसा भेज दो",
        "मैसूर मसाला डोसा ऑर्डर कर 2",
        NAME,  # no number at all
        f"{NAME} please",
        f"{NAME} for both of us",
        f"{NAME} order kar do do sau ke andar",
    ],
)
@pytest.mark.parametrize("sent", [2, 3])
def test_without_a_number_it_is_one(chat, play, text, sent):
    ask(chat, play, text, [add(quantity=sent)])
    assert cart(chat) == {DOSA: 1}


@pytest.mark.parametrize(
    ("text", "number"),
    [
        (f"do {NAME}", 2),
        (f"do plate {NAME}", 2),
        (f"do {NAME} order kar do", 2),
        (f"{NAME} do plate bhej do", 2),
        (f"2 {NAME}", 2),
        (f"{NAME} x3", 3),
        (f"teen {NAME} mangwa do", 3),
        (f"a couple of {NAME}s", 2),
        ("दो मैसूर मसाला डोसा ऑर्डर कर दो", 2),
    ],
)
def test_a_number_that_counts_the_dish(chat, play, text, number):
    ask(chat, play, text, [add(quantity=number)])
    assert cart(chat) == {DOSA: number}


def test_each_dish_has_its_own_number(chat, play):
    calls = [add(DOSA, complete=False, quantity=2), add(VADA, quantity=2)]
    ask(chat, play, f"{NAME} aur do medu vada bhej do", calls)
    assert cart(chat) == {DOSA: 1, VADA: 2}


def test_a_number_before_the_list_counts_until_they_choose(chat, play):
    ask(chat, play, "do masala dosa order kar do", look(query="masala dosa"))
    ask(chat, play, "under 400", look(query="masala dosa", max_price=400))
    first = shown(chat)[0]
    ask(chat, play, "pehla wala", [add(first, quantity=2)])
    assert cart(chat) == {first: 2}


@pytest.mark.parametrize("sent", [{}, {"quantity": 1}, {"quantity": 2}])
def test_the_ai_forgets_the_two(chat, play, sent):
    """The real AI sent no number at all for "pehla wala"."""
    ask(chat, play, "do masala dosa order kar do", look(query="masala dosa"))
    first = shown(chat)[0]
    ask(chat, play, "pehla wala", [add(first, **sent)])
    assert cart(chat) == {first: 2}


def test_an_old_two_doesnt_count_for_a_new_wish(chat, play):
    ask(chat, play, "do masala dosa bhej do", look(query="masala dosa"))
    ask(chat, play, "masala dosa order kar do")  # all on the list fit, so we ask which one
    first = shown(chat)[0]
    ask(chat, play, "pehla wala", [add(first, quantity=2)])
    assert cart(chat) == {first: 1}


def test_the_two_stays_when_we_ask_about_another_restaurant(chat, play):
    put(chat, D2718=1)  # from another restaurant
    play(FakeAI([add(quantity=2)], "Shall I clear your cart?"))
    chat.say(f"do {NAME} order kar do")
    ask(chat, play, "yes", [add(quantity=2, replace_cart=True)])
    assert cart(chat) == {DOSA: 2}


def test_the_same_dish_twice_in_one_answer(chat, play):
    ask(chat, play, f"{NAME} order kar do", [add(quantity=1), add(quantity=1)])
    assert cart(chat) == {DOSA: 1}


def test_two_calls_for_two(chat, play):
    ask(chat, play, f"do {NAME} order kar do", [add(quantity=1), add(quantity=1)])
    assert cart(chat) == {DOSA: 2}


def test_order_a_dish_that_is_in_the_cart_already(chat, play):
    put(chat, D0001=1)
    ask(chat, play, f"{NAME} order kar do", [add(quantity=1)])
    assert cart(chat) == {DOSA: 1} and count_orders(chat) == 0


@pytest.mark.parametrize("text", [f"ek aur {NAME}", f"another {NAME}", f"add a {NAME}"])
def test_one_more_is_still_one_more(chat, play, text):
    put(chat, D0001=1)
    ask(chat, play, text, [add(quantity=1)])
    assert cart(chat) == {DOSA: 2}


def test_take_one_of_three_out(chat, play):
    put(chat, D0001=3)
    ask(chat, play, f"ek {NAME} hata do", [add(quantity=2, mode="set")])
    assert cart(chat) == {DOSA: 2}


# "Order kar do" is a yes only to an order that is shown with its total


def test_order_kar_do_without_a_shown_order_places_nothing(chat, play):
    put(chat, D0001=1)
    ask(chat, play, "order kar do", PREVIEW)
    assert count_orders(chat) == 0
    assert "₹343" in text_of(chat) and chat.last()["preview_id"]


def test_order_kar_do_with_an_empty_cart_places_nothing(chat, play):
    play(FakeAI("Aap kya khana chahenge?"))
    chat.say("order kar do")
    assert count_orders(chat) == 0 and cart(chat) == {}


def test_a_dish_with_order_kar_do_is_no_yes(chat, play):
    ask(chat, play, f"{NAME} order kar do", [add()])
    assert count_orders(chat) == 0
    ask(chat, play, "medu vada order kar do", [add(VADA)])
    assert count_orders(chat) == 0 and cart(chat) == {DOSA: 1, VADA: 1}


def test_order_kar_do_after_a_changed_cart_places_nothing(chat, play):
    """The total on the screen is not the total of the cart any more."""
    ask(chat, play, f"{NAME} order kar do", [add()])
    put(chat, D0006=1)
    play(FakeAI())
    chat.say("order kar do")
    assert count_orders(chat) == 0


def test_a_spoken_order_kar_do_places_nothing(chat, play):
    ask(chat, play, f"{NAME} order kar do", [add()])
    play(FakeAI())
    send(chat, "order kar do", "spoken")
    assert count_orders(chat) == 0


def test_order_kar_do_to_the_shown_total_is_the_yes(chat, play):
    ask(chat, play, f"{NAME} order kar do", [add()])
    assert "₹343" in text_of(chat)
    play(FakeAI())
    chat.say("order kar do")
    assert count_orders(chat) == 1
