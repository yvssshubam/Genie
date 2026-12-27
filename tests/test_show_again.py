""" "Show those three again" and "wo teen kahan gaye?": the earlier list is on the page again.

And the AI can't say "choose from those three" while the page doesn't show them.
"""

import pytest

from app.policy.reply_rules import speaks_of_the_list
from app.policy.show_again import asks_for_the_list
from tests.helpers import FakeAI, open_chat
from tests.test_cart_changes import cart
from tests.test_chat import count_orders
from tests.test_chat_pages import shown_page
from tests.test_menu_chat import send
from tests.test_voice import aloud
from tests.test_waiter import ask, buttons, look, shown, text_of

SPICY = look(spice_min=4)


@pytest.fixture
def chat(server, play):
    """Three dishes, and then the total of one of them: the page has only the order now."""
    chat = open_chat(server, allergies=["peanut"], address_text="1 Test Street")
    ask(chat, play, "something spicy", SPICY)
    chat.three = shown(chat)
    assert len(chat.three) == 3
    ask(chat, play, "mysore masala dosa kar do")
    assert chat.last()["preview_id"] and shown_page(chat)["show"] == "checkout"
    return chat


def on_the_page(chat) -> list[str]:
    """After an order, the website opens the dishes only when the answer itself has them."""
    page = shown_page(chat)
    has_order = any(one["preview_id"] or one["order_id"] for one in chat.page()["messages"])
    if has_order and not page["isNewList"]:
        return []
    return [dish["id"] for dish in page["dishes"]] if page["show"] == "dishes" else []


ASKS = [
    "show those three again",
    "show me those 3 dishes again",
    "where did those three go?",
    "can I see the list again?",
    "go back to the list",
    "show the earlier dishes",
    "wo teen kahan gaye?",
    "woh teeno phir se dikhao",
    "wo dishes wapas dikhao",
    "pehle wali list dikhao",
    "वो तीन कहाँ गए?",
    "वो तीनों फिर से दिखाओ",
    "लिस्ट वापस दिखाओ",
]


@pytest.mark.parametrize("how", ["typed", "spoken"])
@pytest.mark.parametrize("text", ASKS)
def test_the_three_are_on_the_page_again(chat, play, text, how):
    in_cart = cart(chat)
    play(FakeAI())  # no AI is needed
    send(chat, text, how)
    assert on_the_page(chat) == shown(chat) == chat.three
    assert cart(chat) == in_cart and count_orders(chat) == 0


def test_the_words(chat, play):
    ask(chat, play, "show those three again")
    lines = text_of(chat).split("\n")
    assert lines[0] == "Here they are again:"
    assert text_of(chat).endswith("Which one would you like?") and "No listed peanut" in text_of(
        chat
    )
    assert aloud(chat).endswith("Which one would you like?")
    ask(chat, play, "wo teen kahan gaye?")
    assert text_of(chat).startswith("Yeh rahi phir se:")


def test_then_a_name_picks_from_them(chat, play):
    ask(chat, play, "show those three again")
    ask(chat, play, "kadai paneer kar do")
    assert chat.three[1] in cart(chat) or "Clear it and add this" in buttons(chat)
    assert count_orders(chat) == 0


def test_a_yes_to_the_list_orders_nothing(chat, play):
    ask(chat, play, "show those three again")
    play(FakeAI("Which one?"))
    chat.say("yes")
    assert count_orders(chat) == 0


def test_the_page_has_another_list_now(server, play):
    chat = open_chat(server)
    ask(chat, play, "something spicy", SPICY)
    three = shown(chat)
    ask(chat, play, "something mild", look(spice_max=1))
    mild = shown(chat)
    assert len(three) == len(mild) == 3 and three != mild
    ask(chat, play, "show those three again")
    assert on_the_page(chat) == three
    ask(chat, play, "wo teen kahan gaye?")
    assert on_the_page(chat) == mild


def test_those_three_are_not_the_one_after_them(server, play):
    """The page has a list with one dish now. "Those three" is the list before it."""
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "something spicy", SPICY)
    three = shown(chat)
    ask(chat, play, "crab masala from curry leaf 1", look(query="crab masala", max_price=9999))
    assert shown(chat) != three
    ask(chat, play, "show those three again")
    assert on_the_page(chat) == three


def test_after_a_search_that_found_nothing(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "something spicy", SPICY)
    three = shown(chat)
    ask(chat, play, "pizza", look(query="pizza"))
    assert on_the_page(chat) == []
    ask(chat, play, "show those three again")
    assert on_the_page(chat) == three


def test_after_the_order(chat, play):
    ask(chat, play, "yes")
    assert count_orders(chat) == 1
    ask(chat, play, "wo teen kahan gaye?")
    assert on_the_page(chat) == chat.three and count_orders(chat) == 1


def test_a_new_allergy_leaves_one_out(chat, play):
    """Kadai Paneer has dairy. It was on the list, and is not offered again."""
    play(FakeAI("OK."))
    chat.say("I'm allergic to milk")
    ask(chat, play, "show those three again")
    again = on_the_page(chat)
    assert again and set(again) < set(chat.three)
    assert "can still be ordered" in text_of(chat) and "Kadai Paneer" not in text_of(chat)


def test_nothing_was_shown_yet(server, play):
    chat = open_chat(server)
    ask(chat, play, "show those three again")
    assert text_of(chat) == "I haven't shown you any dishes yet. What would you like?"


@pytest.mark.parametrize(
    "text",
    [
        "show me three dosas",
        "show me more",
        "show me other dishes",
        "three masala dosas",
        "where is my order?",
        "teen dosa dikhao",
        "same as last time",
        "wo teen kar do",
        "give me those three",
        "I'll take those three",
        "wo teeno le lo",
        "what is in those dishes?",
        "show my cart",
        "where are my dishes?",
        "show me something spicy again",
    ],
)
def test_other_wishes(text):
    assert asks_for_the_list(text) is None


# What the AI may not say

CLAIMS = [
    "You can choose from the three dishes above.",
    "Please pick one of those three.",
    "Which one of the dishes I showed you would you like?",
    "The three dishes are still on the page.",
    "Aap un teeno mein se koi bhi chun sakte hain.",
    "Upar wali dishes mein se choose kar lijiye.",
    "आप ऊपर की डिश में से चुन सकते हैं।",
]


@pytest.mark.parametrize("claim", CLAIMS)
def test_the_ai_says_choose_and_the_page_has_no_dishes(chat, play, claim):
    """The order is on the page. So our code takes the sentence out and shows the dishes."""
    play(FakeAI(f"Sure. {claim}"))
    chat.say("hmm, let me think about it")
    assert claim not in text_of(chat) and "Sure." in text_of(chat)
    assert on_the_page(chat) == chat.three


@pytest.mark.parametrize("claim", CLAIMS)
def test_no_list_at_all(server, play, claim):
    chat = open_chat(server)
    play(FakeAI(claim))
    chat.say("hmm, let me think about it")
    assert text_of(chat) == "What would you like?" and on_the_page(chat) == []


@pytest.mark.parametrize(
    "words",
    [
        "Which cuisine would you like?",
        "Please pick a dish, or tell me more.",
        "Would you like something mild or spicy?",
        "I can't see your earlier orders.",
        "The dosa takes about 30 minutes.",
        "Aapko kya chahiye?",
    ],
)
def test_other_sentences_stay(words):
    assert not speaks_of_the_list(words)


def test_the_dishes_are_on_the_page(server, play):
    """Then the sentence is true, and stays."""
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "something spicy", SPICY)
    three = shown(chat)
    play(FakeAI(f"Sure. {CLAIMS[1]}"))
    chat.say("hmm, let me think about it")
    assert text_of(chat).strip() == f"Sure. {CLAIMS[1]}" and on_the_page(chat) == three


def test_the_sentence_beside_an_order(server, play):
    """The AI says it, and then adds a dish: the page has the order in the end."""
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "something spicy", SPICY)
    first = shown(chat)[0]
    add = ("add_to_cart", {"dish_id": first, "order_complete": True})
    ask(chat, play, "the first one", [f"{CLAIMS[1]} ", add])
    assert chat.last()["preview_id"] and "those three" not in text_of(chat)


def test_the_ai_is_told_what_the_page_has(chat, play):
    ai = play(FakeAI("Sure."))
    chat.say("hmm, let me think about it")
    assert "not on the page now" in ai.instructions
