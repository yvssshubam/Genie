"""What the speaker reads, and what spoken words do in the chat. Only the AI is a fake."""

import json
import subprocess
from pathlib import Path

import pytest

from app.policy.in_hinglish import say_in
from app.policy.safety import ALLERGEN_NOTE
from tests.helpers import FakeAI, open_chat
from tests.test_chat import with_preview
from tests.test_chat_pages import shown_page
from tests.test_hinglish_chat import cart, count_orders, order_one_dosa, send, text_of
from tests.test_menu_chat import tap
from tests.test_waiter import ask, look

SRC = Path(__file__).parent.parent / "web" / "src"
READ = """
import { answerAloud } from './voice/answerAloud.js'
let text = ''
for await (const part of process.stdin) text += part
console.log(JSON.stringify(answerAloud(JSON.parse(text))))
"""
HOME = "77 Secret Street"


def aloud(chat, page: dict | None = None, order: dict | None = None) -> str:
    """The words for the speaker, made by the website's own code."""
    page = page or chat.page()
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", READ],
        input=json.dumps({"chat": page, "order": order, "address": HOME}),
        capture_output=True,
        cwd=SRC,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def order_on_screen(chat) -> dict:
    preview_id = chat.last()["preview_id"]
    return {"preview": chat.browser.get(f"/api/previews/{preview_id}").json()}


# What is read


def test_the_dishes_with_name_price_and_spice_and_the_allergy_note(server, play):
    chat = open_chat(server, allergies=["peanut"], address_text=HOME)
    tap(chat, play, "Something spicy")
    lines = aloud(chat).split("\n")
    offered = chat.page()["offered"]
    assert lines[0].startswith("Here are 3 dishes that fit")
    for number, dish in enumerate(offered, 1):
        name = dish["name"].replace(" (", " ").replace(")", "")
        assert lines[number].startswith(f"{number}, {name}, {dish['price']} rupees, spice ")
    assert lines[4].startswith("No listed peanut.")
    words = "\n".join(lines)
    assert "₹" not in words and "min" not in words.split("No listed")[0]
    for step in chat.last()["steps"]:
        assert step not in words


def test_an_answer_about_the_same_dishes_does_not_read_them_again(server, play):
    chat = open_chat(server, address_text=HOME)
    tap(chat, play, "Something spicy")
    ask(chat, play, "tell me about the spice levels", "Spice goes from 0 to 5.")
    assert aloud(chat) == "Spice goes from 0 to 5."


def test_a_question_is_read(server, play):
    chat = open_chat(server, address_text=HOME)
    ask(chat, play, "I'm hungry", look())
    assert "?" in aloud(chat)


def test_the_new_allergy_comes_with_its_question_at_the_end(server, play):
    chat = open_chat(server, address_text=HOME, allergies=[])
    ask(chat, play, "something spicy, no peanuts", look(spice_min=4))
    words = aloud(chat)
    assert "No listed peanut." in words and "1, " in words
    assert words.endswith("Should I save it?")


def test_the_order_with_its_total_and_allergy_note_but_no_address(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    with_preview(chat, play)
    order = order_on_screen(chat)
    assert HOME in order["preview"]["address_text"]
    words = aloud(chat, order=order)
    assert "1 Mysore Masala Dosa, 343 rupees, spice 4." in words and "No listed peanut." in words
    assert f"The total is {order['preview']['total']} rupees." in words
    assert words.endswith("Tap the button to place the order.")
    assert "Secret" not in words
    # Even when the page of the order could not be loaded
    assert f"{order['preview']['total']} rupees" in aloud(chat)


def test_a_missing_address_is_asked_for_and_the_total_is_read(server, play):
    chat = open_chat(server, address_text="")
    with_preview(chat, play)
    order = order_on_screen(chat)
    words = aloud(chat, order=order)
    assert f"The total is {order['preview']['total']} rupees." in words
    assert words.endswith(order["preview"]["question"])


def test_the_placed_order_is_read_with_its_total(server, play):
    chat = open_chat(server, address_text=HOME)
    with_preview(chat, play)
    chat.say("yes")
    words = aloud(chat)
    assert words.startswith("Order placed: 1 Mysore Masala Dosa") and words.endswith(" rupees")
    assert "Secret" not in words


def test_a_link_and_an_address_in_the_words_of_the_ai_are_left_out(server):
    chat = open_chat(server)
    page = chat.page()
    text = f"I note *{HOME.lower()}*. See https://example.com/a?b=1 or [the menu](/menu)."
    text += " It is ₹2,000, not ₹200."
    page["messages"].append(
        {"id": 1, "role": "genie", "text": text, "steps": ["Looked"], "preview_id": None}
    )
    assert (
        aloud(chat, page)
        == "I note your address. See or the menu. It is 2000 rupees, not 200 rupees."
    )


def test_a_hinglish_answer_is_read_in_hinglish(server, play):
    chat = open_chat(server, address_text=HOME)
    order_one_dosa(chat, play)
    order = order_on_screen(chat)
    words = aloud(chat, order=order)
    assert f"Total {order['preview']['total']} rupaye hai." in words
    assert words.endswith("Order karne ke liye button dabaiye.")


KITCHEN = say_in("hinglish", ALLERGEN_NOTE)


def test_the_note_about_the_kitchen_is_never_read(server, play):
    """It stays on the screen. The short part before it is read, and so is a question."""
    chat = open_chat(server, address_text=HOME, allergies=[])
    ask(chat, play, "something spicy, no peanuts", look(spice_min=4))
    assert ALLERGEN_NOTE in " ".join(shown_page(chat)["notes"])
    words = aloud(chat)
    assert "No listed peanut." in words and words.endswith("Should I save it?")
    assert "allergen list" not in words and "kitchen" not in words


def test_the_note_is_not_read_beside_an_order_either(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    with_preview(chat, play)
    order = order_on_screen(chat)
    assert ALLERGEN_NOTE in " ".join(order["preview"]["notes"])
    words = aloud(chat, order=order)
    assert "No listed peanut." in words and "kitchen" not in words and "restaurant's" not in words


@pytest.mark.parametrize("language", ["english", "hinglish"])
def test_what_is_in_a_dish_is_read_without_the_note(server, play, language):
    """ "Does it have peanuts?" gets a warning, and that is read."""
    chat = open_chat(server, address_text=HOME)
    question = {
        "english": "does Peanut Chikki have peanuts?",
        "hinglish": "peanut chikki mein peanut hai kya?",
    }
    chat.say(question[language])
    text, note = text_of(chat), {"english": ALLERGEN_NOTE, "hinglish": KITCHEN}[language]
    assert text.endswith(note)
    words = aloud(chat)
    assert words == text.removesuffix(note).strip() and "eanut" in words


def test_the_hinglish_dishes_are_read_without_the_note(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    ask(chat, play, "kuch teekha dikhao", look(spice_min=4))
    assert KITCHEN in " ".join(shown_page(chat)["notes"])
    words = aloud(chat)
    assert "Listed nahi hai: peanut." in words
    assert "kitchen" not in words and "allergen list" not in words


# A spoken yes is not sent by itself


def is_yes(chat, text: str) -> bool:
    body = {"conversation_id": chat.id, "text": text}
    answer = chat.browser.post("/api/chat/is-yes", json=body)
    assert answer.status_code == 200
    return answer.json()["is_yes"]


def test_the_page_can_ask_if_words_would_place_the_order(server, play):
    chat = open_chat(server, address_text=HOME)
    assert not is_yes(chat, "yes")  # no order waits
    with_preview(chat, play)
    before = chat.page()
    for words in ("yes", "Yes, please.", "haan", "हाँ ऑर्डर कर दो", "यस"):
        assert is_yes(chat, words), words
    for words in (
        "make it two",
        "nahi",
        "नहीं",
        "yes but make it two",
        "is it spicy?",
        "no peanuts",
    ):
        assert not is_yes(chat, words), words
    assert chat.page() == before and count_orders(chat) == 0  # asking changes nothing


def test_without_an_address_a_yes_places_nothing(server, play):
    chat = open_chat(server, address_text="")
    with_preview(chat, play)
    assert not is_yes(chat, "yes")


def test_the_words_of_somebody_elses_chat_are_not_read(server, play):
    chat, other = open_chat(server), open_chat(server)
    body = {"conversation_id": chat.id, "text": "yes"}
    assert other.browser.post("/api/chat/is-yes", json=body).status_code == 404


def test_a_yes_that_was_sent_with_a_tap_places_the_order(server, play):
    """The page marks it as typed: the person read the words and tapped Send."""
    chat = open_chat(server, address_text=HOME)
    with_preview(chat, play)
    send(chat, "yes", "spoken")  # by itself: still never
    assert count_orders(chat) == 0
    send(chat, "yes", "typed")
    assert count_orders(chat) == 1


# What spoken words do, in Hindi letters: that is how a Hindi microphone writes them


@pytest.mark.parametrize("how", ["spoken", "typed"])
def test_a_spoken_allergy_counts_in_the_same_message(server, play, how):
    chat = open_chat(server, allergies=[])
    play(FakeAI(look(spice_min=4)))  # this AI ignores the allergy
    send(chat, "नो पीनट्स, कुछ स्पाइसी दिखाओ", how)
    assert chat.browser.get("/api/cart").json()["avoid_allergens"] == ["peanut"]
    assert "Listed nahi hai: peanut." in text_of(chat)


@pytest.mark.parametrize("words", ["हाँ", "यस", "ओके", "हाँ ऑर्डर कर दो"])
def test_a_spoken_yes_in_hindi_letters_asks_for_a_tap(server, play, words):
    chat = open_chat(server)
    order_one_dosa(chat, play)
    send(chat, words, "spoken")
    assert count_orders(chat) == 0
    assert text_of(chat).startswith("Order karne ke liye button dabaiye.")


@pytest.mark.parametrize("words", ["नहीं", "नो", "अभी नहीं"])
def test_a_spoken_no_closes_the_order(server, play, words):
    chat = open_chat(server)
    order_one_dosa(chat, play)
    send(chat, words, "spoken")
    assert text_of(chat).startswith("Theek hai, order nahi kiya.")
    chat.say("haan")  # there is no open order any more
    assert count_orders(chat) == 0


def test_a_spoken_number_changes_the_quantity(server, play):
    chat = open_chat(server)
    order_one_dosa(chat, play)
    send(chat, "तीन कर दो", "spoken")
    assert list(cart(chat).values()) == [3]
    assert count_orders(chat) == 0
