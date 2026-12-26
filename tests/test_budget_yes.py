""" "Chalega", "fine" and "that's okay" alone are a yes to our budget question, and to nothing else.
They never place an order: the question with the exact amount always follows."""

import pytest

from app.db.models import Conversation
from app.db.session import transaction
from app.policy.chat_words import is_clear_yes, says_not_okay, says_okay
from app.services import chat as chat_service
from tests.helpers import FakeAI, open_chat
from tests.test_chat import DOSA, PREVIEW, count_orders, with_preview
from tests.test_voice import is_yes, send

pytestmark = pytest.mark.usefixtures("one_version")

HOME = "77 Secret Street"
OKAY = ["chalega", "Chalega.", "चलेगा", "fine", "Fine!", "that's okay", "That’s ok", "thats okay"]
NOT_OKAY = ["nahi chalega", "Nahin chalega.", "नहीं चलेगा", "chalega nahi", "not fine", "Not okay"]
NOT_PLACED = "OK, I didn't place the order."
NOT_PLACED_HINGLISH = "Theek hai, order nahi kiya."


def question(chat) -> str:
    return chat.last()["text"]


def is_second(chat) -> bool:
    last = chat.last()
    return last["asks_again"] and "Shall I order" in last["text"] and "exactly ₹343" in last["text"]


def is_second_in_any_language(chat) -> bool:
    return is_second(chat) or (chat.last()["asks_again"] and "poore ₹343" in question(chat))


# The words


@pytest.mark.parametrize("text", OKAY)
def test_these_words_say_okay_and_are_no_clear_yes(text):
    assert says_okay(text) and not says_not_okay(text) and not is_clear_yes(text)


@pytest.mark.parametrize("text", NOT_OKAY)
def test_these_words_are_a_no(text):
    assert says_not_okay(text) and not says_okay(text) and not is_clear_yes(text)


@pytest.mark.parametrize(
    "text",
    [
        "chalega?",
        "fine?",
        "300 chalega",
        "kuch bhi chalega",
        "nuts nahi chalega",
        "fine, but make it two",
        "that's okay for two people",
        "anything is fine",
        "chalega par ek aur",
        "",
    ],
)
def test_one_more_word_or_a_question_is_neither(text):
    assert not says_okay(text) and not says_not_okay(text)


# The answer to the budget question


@pytest.mark.parametrize("words", OKAY)
def test_a_yes_to_the_budget_question_leads_to_the_second_question(server, play, words):
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    assert question(chat).endswith("Is that okay?")
    ai = play(FakeAI())
    chat.say(words)
    assert ai.requests == [] and count_orders(chat) == 0
    assert is_second_in_any_language(chat)
    chat.say("yes")
    assert count_orders(chat) == 1


@pytest.mark.parametrize("words", ["chalega", "fine", "that's okay"])
def test_the_same_in_a_hinglish_chat(server, play, words):
    chat = open_chat(server, budget=300, address_text=HOME)
    chat_in_hinglish(chat, play)
    assert question(chat).endswith("Chalega?")
    chat.say(words)
    assert count_orders(chat) == 0 and is_second_in_any_language(chat)


def chat_in_hinglish(chat, play) -> None:

    play(FakeAI([("add_to_cart", {"dish_id": DOSA, "quantity": 1})], PREVIEW))
    chat.say("ek mysore masala dosa order kar do")


@pytest.mark.parametrize("words", ["chalega", "fine", "that's okay"])
def test_the_words_said_again_and_again_never_place_an_order(server, play, words):
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    chat.say(words)
    assert is_second_in_any_language(chat)
    for _ in range(3):  # "Shall I order ... for exactly ₹343?" needs a clear yes
        play(FakeAI("Shall I do anything else?"))
        chat.say(words)
        assert count_orders(chat) == 0


@pytest.mark.parametrize("words", ["chalega", "fine", "that's okay"])
def test_shall_i_order_needs_a_clear_yes(server, play, words):
    chat = open_chat(server, budget=1000, address_text=HOME)
    with_preview(chat, play)
    assert question(chat).startswith("Here is your order. Shall I order")
    assert not is_yes(chat, words)
    ai = play(FakeAI("Anything else?"))
    chat.say(words)
    assert len(ai.requests) == 1  # as before: the AI gets it
    assert count_orders(chat) == 0


def test_an_order_above_2000_within_the_budget_has_no_budget_question(server, play):
    chat = open_chat(server, budget=5000, address_text=HOME)
    with_preview(chat, play, quantity=6)
    play(FakeAI("Anything else?"))
    chat.say("chalega")
    assert count_orders(chat) == 0 and not chat.last()["asks_again"]


def test_with_a_missing_address_nothing_is_a_yes(server, play):
    chat = open_chat(server, budget=300, address_text="")
    with_preview(chat, play)
    assert not is_yes(chat, "chalega")
    play(FakeAI("Anything else?"))
    chat.say("chalega")
    assert count_orders(chat) == 0


@pytest.mark.parametrize("words", ["chalega", "fine", "that's okay"])
def test_the_words_place_nothing_when_the_budget_grew_in_that_moment(server, play, words):
    """Then the order is not above it any more, and one clear yes would be enough."""
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    with transaction() as db:
        conversation = db.get_one(Conversation, chat.id)
        state = chat_service.read_state(conversation)
        state.budget = 1000
        chat_service.save_state(db, conversation, state)
    chat.say(words)
    assert count_orders(chat) == 0 and is_second_in_any_language(chat)
    chat.say("yes")
    assert count_orders(chat) == 1


def test_a_new_budget_in_the_chat_asks_the_budget_question_again(server, play):
    chat = open_chat(server, budget=1000, address_text=HOME)
    with_preview(chat, play)
    chat.browser.post("/api/chat/budget", json={"conversation_id": chat.id, "amount": 200})
    assert question(chat).endswith("Is that okay?")
    chat.say("that's okay")
    assert count_orders(chat) == 0 and is_second(chat)


def test_a_spoken_chalega_waits_for_a_tap_and_places_nothing(server, play):
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    assert is_yes(chat, "chalega") and is_yes(chat, "that's okay")
    send(chat, "chalega", "spoken")
    assert count_orders(chat) == 0 and not chat.last()["asks_again"]


def test_a_clear_yes_works_as_before(server, play):
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    chat.say("yes")
    assert count_orders(chat) == 0 and is_second(chat)
    chat.say("yes")
    assert count_orders(chat) == 1


# The no


@pytest.mark.parametrize("words", NOT_OKAY)
def test_a_no_to_the_budget_question(server, play, words):
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    ai = play(FakeAI())
    assert not is_yes(chat, words)
    chat.say(words)
    assert ai.requests == [] and count_orders(chat) == 0
    last = chat.last()
    assert last["preview_id"] is None  # the order is closed
    assert last["text"].startswith((NOT_PLACED, NOT_PLACED_HINGLISH))
    assert chat.browser.get("/api/cart").json()["items"]  # the cart stays
    play(FakeAI("What would you like?"))
    chat.say("yes")
    assert count_orders(chat) == 0


@pytest.mark.parametrize("words", ["nahi chalega", "not fine"])
def test_a_no_to_the_second_question(server, play, words):
    chat = open_chat(server, budget=300, address_text=HOME)
    with_preview(chat, play)
    chat.say("yes")
    ai = play(FakeAI())
    chat.say(words)
    assert ai.requests == [] and count_orders(chat) == 0 and chat.last()["preview_id"] is None
