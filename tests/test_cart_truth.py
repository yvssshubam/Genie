"""What Genie says about the cart is what the server has. Only our code says that it is empty.

The AI is a fake that says or does the wrong thing.
"""

import pytest

from app.genie.stream import history_for_ai
from app.genie.turn import Turn
from app.policy import reply_rules
from app.services.chat_state import ChatState
from tests.helpers import FakeAI, open_chat
from tests.test_cart_on_screen import DOSA, OTHER, set_to
from tests.test_chat import with_preview
from tests.test_voice import aloud
from tests.test_waiter import ask, buttons, cart_of, look, text_of

pytestmark = pytest.mark.usefixtures("one_version")

NOTHING = "Your cart is already empty, so there's nothing to remove."
YES, KEEP = "Yes, take it out", "Keep it"
HAS_DOSA = "Your cart has 1 Mysore Masala Dosa, ₹343."


def with_dosa(server, *dishes, **profile):
    """The dish comes from an Add button, so Genie's chat knows nothing of it."""
    chat = open_chat(server, address_text="1 Test Street", **profile)
    for dish in dishes or (DOSA,):
        assert chat.browser.post("/api/cart/add", json={"dish_id": dish}).status_code == 200
    return chat


# The bug: "already empty", and the dish is still there


@pytest.mark.parametrize("how", ["typed", "spoken"])
def test_an_ai_that_did_not_look_can_not_say_that_the_cart_is_empty(server, play, how):
    chat = with_dosa(server)
    play(FakeAI(NOTHING))
    chat.say("remove it") if how == "typed" else say_aloud(chat, "remove it")
    assert text_of(chat) == f"{HAS_DOSA} Shall I take it out?"
    assert buttons(chat) == [YES, KEEP]
    assert cart_of(chat) == [DOSA]


def say_aloud(chat, text):
    body = {"conversation_id": chat.id, "text": text, "how": "spoken"}
    assert chat.browser.post("/api/chat", json=body).status_code == 200


def test_the_wrong_dish_id_is_no_empty_cart(server, play):
    chat = with_dosa(server)
    play(FakeAI([set_to(OTHER, 0)], NOTHING))
    chat.say("remove it")
    assert chat.last()["steps"] == ["This dish is not in your cart."]
    assert text_of(chat) == f"{HAS_DOSA} Shall I take it out?" and cart_of(chat) == [DOSA]


@pytest.mark.parametrize("answer", [YES, "yes", "take it out"])
def test_the_yes_takes_it_out_without_an_ai(server, play, answer):
    chat = with_dosa(server)
    play(FakeAI(NOTHING))
    chat.say("remove it")
    ai = play(FakeAI())
    chat.say(answer)
    assert ai.requests == [] and cart_of(chat) == []
    assert text_of(chat) == "Your cart is empty now."


def test_keep_it_keeps_it(server, play):
    chat = with_dosa(server)
    play(FakeAI(NOTHING))
    chat.say("remove it")
    chat.say(KEEP)
    assert cart_of(chat) == [DOSA] and "your cart stays as it is" in text_of(chat)


def test_with_several_dishes_we_ask_which_one(server, play):
    chat = with_dosa(server, DOSA, OTHER)
    play(FakeAI(NOTHING))
    chat.say("remove it")
    assert text_of(chat).endswith("Which one shall I take out?") and len(buttons(chat)) == 3
    chat.say(buttons(chat)[1])
    assert cart_of(chat) == [DOSA] and chat.last()["preview_id"]  # the new order shows


def test_a_question_about_the_cart_gets_no_offer_to_remove(server, play):
    chat = with_dosa(server)
    ask(chat, play, "what is in my cart?", "Your cart is empty.")
    assert text_of(chat) == HAS_DOSA and buttons(chat) == []


# It is true, and our code says it


@pytest.mark.parametrize(
    "words", ["Done.", "I removed it. Your cart is empty now.", NOTHING, "Your cart is cleared."]
)
def test_after_the_last_dish_our_code_says_it_once(server, play, words):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0)], words))
    chat.say("remove it")
    assert cart_of(chat) == []
    assert text_of(chat).count("Your cart is empty now.") == 1
    assert text_of(chat).count("empty") == 1


def test_removed_twice_is_said_once(server, play):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0)], [set_to(DOSA, 0)], NOTHING))
    chat.say("remove it")
    assert text_of(chat) == "Your cart is empty now."


def test_the_rest_of_the_answer_comes_after_it(server, play):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0)], "Your cart is empty now. Would you like something sweet?"))
    chat.say("remove it")
    assert text_of(chat) == "Your cart is empty now. Would you like something sweet?"


def test_a_question_in_the_same_sentence_is_not_lost(server, play):
    chat = open_chat(server)
    ask(chat, play, "clear my cart", "Your cart is empty, so what would you like?")
    assert text_of(chat) == "Your cart is empty. What would you like?"


def test_also_when_the_ai_breaks_off_after_removing(server, play):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0)], RuntimeError("gone")))
    chat.say("remove it")
    assert text_of(chat).startswith("Your cart is empty now.") and cart_of(chat) == []


@pytest.mark.parametrize("words", ["Aapka cart khaali kar diya hai. Kuch aur chahiye?", "Ho gaya."])
def test_in_hinglish(server, play, words):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0)], words))
    chat.say("ye dosa hata do")
    assert "Aapka cart ab khaali hai." in text_of(chat)
    assert text_of(chat).count("khaali") == 1


def test_in_hinglish_when_it_is_not_true(server, play):
    chat = with_dosa(server)
    play(FakeAI("Aapka cart pehle se khaali hai, hatane ke liye kuch nahi hai."))
    chat.say("ye dosa wala order hata do")
    assert text_of(chat) == "Aapke cart mein 1 Mysore Masala Dosa hai, ₹343. Ise hata doon?"
    chat.say("haan")
    assert cart_of(chat) == [] and text_of(chat) == "Aapka cart ab khaali hai."


def test_nothing_is_added_when_the_cart_keeps_a_dish(server, play):
    chat = with_dosa(server, DOSA, OTHER)
    play(FakeAI([set_to(OTHER, 0)], "I took it out."))
    chat.say("remove the other one")
    assert text_of(chat) == "I took it out." and cart_of(chat) == [DOSA]


@pytest.mark.parametrize(
    ("sentence", "is_claim"),
    [
        (NOTHING, True),
        ("Your cart is now empty.", True),
        ("Your cart looks empty right now!", True),
        ("I have emptied your cart.", True),
        ("I've cleared the cart for you.", True),
        ("There is nothing in your cart.", True),
        ("There's nothing left to remove.", True),
        ("You don't have any dishes in your cart.", True),
        ("You have no items in your cart.", True),
        ("Aapka cart khaali hai.", True),
        ("Cart khali kar diya gaya hai.", True),
        ("Aapke cart mein kuch nahi hai.", True),
        ("आपका कार्ट खाली है।", True),
        ("Your cart isn't empty.", False),
        ("Your cart is not empty.", False),
        ("Shall I empty your cart?", False),
        ("Should I clear your cart and add this dish instead?", False),
        ("Kya main cart khaali kar doon?", False),
        ("I can add it once your cart is empty.", False),
        ("Your cart has 1 Masala Dosa.", False),
        ("I removed it.", False),
        ("There is nothing spicy here.", False),
    ],
)
def test_which_sentences_say_that_the_cart_is_empty(sentence, is_claim):
    assert reply_rules.says_empty_cart(sentence) is is_claim


def test_the_ai_does_not_read_old_words_about_an_empty_cart():
    """They made the real AI doubt a cart that was filled with a button meanwhile."""
    turn = Turn(None, None, "remove it", ChatState())
    turn.history = [
        ("user", "remove the dosa"),
        ("genie", "Your cart is empty now. Something else?"),
        ("user", "no"),
        ("genie", "Aapka cart ab khaali hai."),
    ]
    sent = [message.parts[0].content for message in history_for_ai(turn)]
    assert sent[1] == "Something else?" and len(sent) == 4 and sent[3]
    assert "empty" not in "".join(sent) and "khaali" not in "".join(sent)


# An order on the screen that is not true any more


def take_out(chat, dish=DOSA) -> None:
    body = {"dish_id": dish, "quantity": 0}
    assert chat.browser.post("/api/cart/quantity", json=body).status_code == 200


@pytest.mark.parametrize("text", ["write a python program", "does it have peanuts?"])
def test_an_old_order_is_not_shown_again(server, play, text):
    chat = open_chat(server, address_text="1 Test Street")
    with_preview(chat, play)
    take_out(chat)
    chat.say(text)
    assert chat.last()["preview_id"] is None and "Shall I order" not in text_of(chat)


@pytest.mark.parametrize("how", ["typed", "spoken"])
def test_a_yes_to_an_old_order_places_nothing_and_says_what_is_there(server, play, how):
    chat = open_chat(server, address_text="1 Test Street")
    with_preview(chat, play)
    take_out(chat)
    chat.say("yes") if how == "typed" else say_aloud(chat, "yes")
    assert text_of(chat) == "I didn't place the order. Your cart is empty now."
    assert chat.last()["preview_id"] is None
    assert chat.browser.get("/api/orders").json()["orders"] == []


def test_the_button_of_an_old_page_places_nothing(server, play):
    chat = open_chat(server, address_text="1 Test Street")
    with_preview(chat, play)
    message = chat.last()
    take_out(chat)
    for path, body in (
        ("/api/chat/confirm", {"message_id": message["id"]}),
        (f"/api/previews/{message['preview_id']}/approve", None),
    ):
        answer = chat.browser.post(path, json=body)
        assert (answer.status_code, answer.json()["code"]) == (409, "CART_CHANGED")
    assert chat.browser.get("/api/orders").json()["orders"] == []


def test_dishes_to_choose_from_come_after_the_empty_cart(server, play):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0), *look(spice_min=4)]))
    chat.say("remove it, and show me something spicy")
    assert text_of(chat).startswith("Your cart is empty now.") and len(chat.page()["offered"]) == 3


# Read aloud: the browser and Gnani say the same (aloud() compares them)


def test_the_speaker_says_it_too(server, play):
    chat = with_dosa(server)
    play(FakeAI(NOTHING))
    chat.say("remove it")
    assert aloud(chat).startswith("Your cart has 1 Mysore Masala Dosa, 343 rupees.")
    assert "Shall I take it out?" in aloud(chat)
    chat.say("yes")
    assert aloud(chat) == "Your cart is empty now."


def test_the_speaker_says_it_in_hinglish(server, play):
    chat = with_dosa(server)
    play(FakeAI([set_to(DOSA, 0)], "Ho gaya."))
    chat.say("ye dosa hata do")
    assert aloud(chat).startswith("Aapka cart ab khaali hai.")


def test_a_tap_about_an_allergy_brings_no_old_order_back(server, play):
    chat = open_chat(server, address_text="1 Test Street")
    complete = ("add_to_cart", {"dish_id": DOSA, "order_complete": True})
    ask(chat, play, "something spicy, no peanuts", look(spice_min=4))
    # The one on the list is from another restaurant, so the AI reads this.
    ask(chat, play, "the mysore masala dosa from Chaat Hub 1", [complete])
    assert chat.last()["preview_id"] and chat.page()["allergy_question"] == ["peanut"]
    take_out(chat)
    body = {"conversation_id": chat.id, "allergens": ["peanut"], "answer": "this_chat"}
    page = chat.browser.post("/api/chat/allergy", json=body).json()
    assert page["messages"][-1]["preview_id"] is None
    assert "Shall I order" not in page["messages"][-1]["text"]
