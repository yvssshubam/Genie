"""What the speaker reads, and what spoken words do in the chat. Only the AI is a fake."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from app.genie.words import WHICH_ONE
from app.policy.in_hinglish import say_in, still_english
from app.policy.safety import ALLERGEN_NOTE, base_name
from app.seed import read_json
from app.services.aloud import NO_AI, SIZES, answer_aloud
from app.services.chat import ChatPage
from app.services.order_answers import PreviewPage
from tests.helpers import FakeAI, open_chat
from tests.test_chat import add, with_preview
from tests.test_chat_pages import shown_page
from tests.test_hinglish_chat import cart, count_orders, order_one_dosa, send, text_of
from tests.test_menu_chat import tap
from tests.test_waiter import ask, look

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

SRC = Path(__file__).parent.parent / "web" / "src"
READ = """
import { answerAloud } from './voice/answerAloud.js'
let text = ''
for await (const part of process.stdin) text += part
console.log(JSON.stringify(answerAloud(JSON.parse(text))))
"""
HOME = "77 Secret Street"
KITCHEN = say_in("hinglish", ALLERGEN_NOTE)
NO_PEANUT = f"No listed peanut. {ALLERGEN_NOTE}"
AT_CHAAT_HUB = {"restaurant_name": "Chaat Hub 1"}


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
    words = json.loads(done.stdout)
    shown = PreviewPage(**order["preview"]) if order else None
    assert answer_aloud(ChatPage(**page), shown, HOME) == words  # Gnani reads the same
    return words


def order_on_screen(chat) -> dict:
    preview_id = chat.last()["preview_id"]
    return {"preview": chat.browser.get(f"/api/previews/{preview_id}").json()}


def message(text: str, role: str = "genie", steps: list[str] = ()) -> dict:
    empty = {"preview_id": None, "order_id": None, "asks_again": False}
    when = "2026-12-26T12:00:00Z"
    return {"id": 1, "role": role, "text": text, "steps": [*steps], "created_at": when} | empty


# What is read


def says(dish: dict) -> str:
    return f"{base_name(dish['name'])}, {dish['price']} rupees."


def test_several_dishes_are_only_names_and_prices_and_the_question(server, play):
    chat = open_chat(server, allergies=["peanut"], address_text=HOME)
    tap(chat, play, "Something spicy")
    dishes = " ".join(says(dish) for dish in chat.page()["offered"])
    assert aloud(chat) == f"{dishes} Which one would you like?"
    assert text_of(chat).startswith("Here are 3 dishes that fit")  # the screen has all of it
    assert "No listed peanut." in text_of(chat) and "Spice " in text_of(chat)


def test_one_dish(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    ask(chat, play, "medu vada from Chaat Hub 1", look(query="medu vada", **AT_CHAAT_HUB))
    [dish] = chat.page()["offered"]
    assert aloud(chat) == f"{says(dish)} Shall I add it to your cart?"


def test_one_dish_and_several_in_hinglish(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    ask(chat, play, "Chaat Hub 1 se medu vada dikhao", look(query="medu vada", **AT_CHAAT_HUB))
    [dish] = chat.page()["offered"]
    assert aloud(chat) == f"{says(dish)} Cart mein daal doon?"
    ask(chat, play, "kuch teekha dikhao", look(spice_min=4))
    dishes = " ".join(says(dish) for dish in chat.page()["offered"])
    assert aloud(chat) == f"{dishes} Kaunsa chahiye?"
    assert "Kaunsi chahiye?" in text_of(chat)


def dish_text(number: int, name: str, price: int, place: str = "Chaat Hub 1") -> str:
    return (
        f"{number}. {name}, ₹{price}. Spice 3, about 24 min. From {place}, a South Indian "
        "restaurant rated 4.1. Dish rated 4.4. Best rated."
    )


@pytest.mark.parametrize(
    ("dishes", "words"),
    [
        # The price tells them apart
        (
            [("Masala Dosa (Large)", 343), ("Masala Dosa (Regular)", 286)],
            "Masala Dosa, 343 rupees. Masala Dosa, 286 rupees.",
        ),
        # The same price: the size does
        (
            [("Masala Dosa (Large)", 286), ("Masala Dosa", 286), ("Masala Dosa (Combo)", 300)],
            "Large Masala Dosa, 286 rupees. Masala Dosa, 286 rupees. Masala Dosa, 300 rupees.",
        ),
        (
            [("Veg Thali (Coastal) (Large)", 286), ("Veg Thali (Large)", 286)],
            "Coastal Large Veg Thali, 286 rupees. Large Veg Thali, 286 rupees.",
        ),
        # The same size too: only the restaurant is left
        (
            [("Masala Dosa (Large)", 286), ("Masala Dosa (Large)", 286, "Tasty House 2")],
            "Large Masala Dosa from Chaat Hub 1, 286 rupees. "
            "Large Masala Dosa from Tasty House 2, 286 rupees.",
        ),
        ([("Veg Thali (Coastal) (Large)", 286)], "Veg Thali, 286 rupees."),
    ],
)
def test_two_versions_of_one_dish(server, dishes, words):
    page = open_chat(server).page()
    lines = [dish_text(number, *dish) for number, dish in enumerate(dishes, 1)]
    text = "\n".join(["Chaat Hub 1 has more than one version:", *lines, "", WHICH_ONE])
    page["messages"].append(message(text))
    assert aloud(None, page) == f"{words} Which one would you like?"
    page["language"], page["messages"][-1]["text"] = "hinglish", say_in("hinglish", text)
    in_hinglish = words.replace(
        "Large Masala Dosa from Chaat Hub 1", "Chaat Hub 1 ka Large Masala Dosa"
    ).replace("Large Masala Dosa from Tasty House 2", "Tasty House 2 ka Large Masala Dosa")
    assert aloud(None, page) == f"{in_hinglish} Kaunsa chahiye?"


def test_a_blocked_dish_says_why_in_one_sentence(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    ask(chat, play, "peanut chikki", look(query="peanut chikki"))
    offered = chat.page()["offered"]
    parts = ["Peanut Chikki has peanut, so I can't offer it.", *map(says, offered)]
    if offered:
        parts.append("Would you like one of these?")
        assert aloud(chat) == " ".join(parts)
    else:
        assert aloud(chat) == f"{parts[0]} What would you like instead?"


def test_a_dish_that_is_not_there_says_so(server):
    page = open_chat(server).page()
    first = "There is no Masala Dosa at Chaat Hub 1. This is the closest:"
    ask_it = "Shall I add it to your cart?"
    page["messages"].append(message(f"{first}\n{dish_text(1, 'Rava Upma', 90)}\n\n{ask_it}"))
    words = "There is no Masala Dosa at Chaat Hub 1. Rava Upma, 90 rupees."
    assert aloud(None, page) == f"{words} {ask_it}"


# Under or above a list of dishes. On the screen only.
ON_THE_SCREEN = [
    "Here are 3 dishes that fit, all with the spice level you asked for:",
    "I'm not sure which one you mean:",
    "Your usual is Masala Dosa from Chaat Hub 1, ₹286.",
    "Last time you had Masala Dosa from Chaat Hub 1. Today it costs ₹286.",
    "These are your usuals:",
    "You might like these. For lunch, based on your last order and top ratings.",
    "You might like this one. For tonight, the best rated that fit your food rules.",
    "You might like these. For dinner, based on your South Indian and Desserts orders.",
    "1 more restaurant has it.",
    "12 more restaurants have it.",
    "1 more version is on the menu.",
    "4 more versions are on the menu.",
    "You have seen every restaurant that has it. These are other sizes.",
    "Only desserts match.",
    "This one takes longer: Masala Dosa.",
    "These take longer: Masala Dosa, Rava Upma.",
    "Only one place has this right now. It's rated 2.5 out of 5, which is on the lower side.",
    "Chaat Hub 1 is rated 2.5 out of 5, which is on the lower side.",
    "These have lower ratings: Chaat Hub 1 (2.5) and Tasty House 2 (2.9).",
    "These restaurants are in Mumbai, far from you in Bengaluru.",
    f"No listed peanut or soy. {ALLERGEN_NOTE}",
]
# Said there too.
STILL_SAID = {
    "The restaurant data doesn't cover sesame, so we can't check for it.": (
        "The restaurant data doesn't cover sesame, so we can't check for it."
    ),
    "Our menu doesn't say how light a dish is.": "Our menu doesn't say how light a dish is.",
    "I kept to your usual budget of ₹300. Keep it, or do you want another limit for this chat?": (
        "I kept to your usual budget of 300 rupees. "
        "Keep it, or do you want another limit for this chat?"
    ),
    "Last time you had 2 Masala Dosa from Chaat Hub 1. Today one costs ₹286.": (
        "Last time you had 2 Masala Dosa from Chaat Hub 1."
    ),
    "Chaat Hub 1 is closed right now.": "Chaat Hub 1 is closed right now.",
}


@pytest.mark.parametrize("language", ["english", "hinglish"])
@pytest.mark.parametrize("text", [*ON_THE_SCREEN, *STILL_SAID])
def test_what_is_said_around_the_dishes(server, language, text):
    """Our own sentences, as they are in the chat. A new wording there fails here."""
    assert still_english(text) == []
    page = open_chat(server).page()
    page["language"] = language
    above = say_in(language, text)
    page["messages"].append(message(f"{above}\n{dish_text(1, 'Rava Upma', 90)}\n\n{above}"))
    words = aloud(None, page).replace("Rava Upma, 90 rupees.", "|")
    if text in ON_THE_SCREEN:
        assert words == "|"
    elif language == "english":
        assert words == f"{STILL_SAID[text]} | {STILL_SAID[text]}"
    else:
        before, after = words.split(" | ")
        assert before == after and len(before) > 10


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("It is Spice 4: quite hot (4/5).", "It is Spice 4, quite hot, 4 out of 5."),
        ("Masala Dosa (spice 4) takes 24–30 min", "Masala Dosa, spice 4, takes 24-30 min."),
        ('- Dosa: 10% off & "hot"', "Dosa, 10 percent off and hot."),
        ("Removed Masala Dosa (Large). Your cart is empty.", None),
        (
            "I swapped Masala Dosa (Large) for Masala Dosa (Regular).",
            "I swapped Large Masala Dosa for Regular Masala Dosa.",
        ),
        ("That's 2 Masala Dosa (Large) now.", "That's 2 Masala Dosa now."),
        (
            "Did you mean Chaat Hub 1 (Chaat, rated 4.2) or Chaat Hub 2 (Chaat, rated 3.9, "
            "closed right now)?",
            "Did you mean Chaat Hub 1 or Chaat Hub 2, closed right now?",
        ),
        ("I'm back at 1:30 PM.", "I'm back at 1 30 PM."),
    ],
)
def test_no_brackets_colons_or_symbols(server, text, words):
    page = open_chat(server).page()
    page["messages"].append(message(text))
    spoken = aloud(None, page)
    assert not set(spoken) & set('()[]:;/&%₹"*#–—')
    if words:
        assert spoken == words


def test_every_size_of_the_dataset_is_known():
    names = {dish["name"] for dish in read_json("dishes.json")}
    assert {size for name in names for size in re.findall(r"\(([^)]*)\)", name)} == {*SIZES}


def test_an_answer_about_the_same_dishes_does_not_read_them_again(server, play):
    chat = open_chat(server, address_text=HOME)
    tap(chat, play, "Something spicy")
    ask(chat, play, "tell me about the spice levels", "Spice goes from 0 to 5.")
    assert aloud(chat) == "Spice goes from 0 to 5."


def test_the_question_which_version_is_read_by_both_voices(server, play):
    chat = open_chat(server, address_text=HOME)
    ask(chat, play, "one rava upma from Chaat Hub 1", [("add_to_cart", {"dish_id": "D0003"})])
    dishes = " ".join(says(dish) for dish in chat.page()["offered"])
    assert aloud(chat) == f"{dishes} Which one would you like?"


def test_a_question_is_read(server, play):
    chat = open_chat(server, address_text=HOME)
    ask(chat, play, "I'm hungry", look())
    assert "?" in aloud(chat)


def test_the_new_allergy_comes_with_its_question_at_the_end(server, play):
    chat = open_chat(server, address_text=HOME, allergies=[])
    ask(chat, play, "something spicy, no peanuts", look(spice_min=4))
    words = aloud(chat)
    assert all(says(dish) in words for dish in chat.page()["offered"])
    assert words.endswith("Which one would you like? You mentioned peanut. Should I save it?")


def test_the_order_question_has_the_dish_and_the_total_and_no_address(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    with_preview(chat, play)
    order = order_on_screen(chat)
    assert HOME in order["preview"]["address_text"]
    words = aloud(chat, order=order)
    assert words == (
        "1 Mysore Masala Dosa. The total is 343 rupees. Tap the button to place the order."
    )
    # Even when the page of the order could not be loaded
    assert f"{order['preview']['total']} rupees" in aloud(chat)


def test_an_order_with_two_sizes_and_a_change_of_the_cart(server, play):
    chat = open_chat(server, address_text=HOME)
    with_preview(chat, play)
    page, order = chat.page(), order_on_screen(chat)
    [one] = order["preview"]["items"]
    order["preview"]["items"] = [
        one | {"name": "Masala Dosa (Large)", "quantity": 2},
        one | {"name": "Masala Dosa (Regular)"},
        one | {"name": "Rava Upma (Large)"},
    ]
    order["preview"]["notes"] = ["Also avoiding: soy (you said this in chat).", NO_PEANUT]
    page["messages"][-1]["text"] = (
        "I swapped Medu Vada (Large) for Rava Upma (Large). The total went up from ₹300 to ₹343."
        "\nHere is your order: 2 Masala Dosa (Large) from Chaat Hub 1. "
        "The total is ₹343, ₹143 over your ₹200 budget. Is that okay?"
    )
    assert aloud(chat, page, order) == (
        "I swapped Medu Vada for Rava Upma. "
        "2 Large Masala Dosa, 1 Regular Masala Dosa, 1 Rava Upma. "
        "The total is 343 rupees, 143 rupees over your 200 rupee budget. Is that okay? "
        "Tap the button to place the order."
    )


def test_an_order_above_the_budget_in_hinglish(server, play):
    """The order and the total are said once, and in the end there is one question."""
    chat = open_chat(server, address_text=HOME, budget=300)
    play(FakeAI([add()]))
    chat.say("ek mysore masala dosa order kar do")
    assert aloud(chat, order=order_on_screen(chat)) == (
        "1 Mysore Masala Dosa. "
        "Total 343 rupees hai, aapke 300 rupees ke budget se 43 rupees upar. Chalega? "
        "Order karne ke liye button dabaiye."
    )
    chat.say("haan kar do")
    assert aloud(chat, order=order_on_screen(chat)) == (
        "1 Mysore Masala Dosa. "
        "Total 343 rupees hai, aapke 300 rupees ke budget se 43 rupees upar. "
        "Order karne ke liye button dabaiye."
    )


def test_a_total_on_the_page_that_is_newer_than_the_message(server, play):
    chat = open_chat(server, address_text=HOME, budget=300)
    with_preview(chat, play)
    order = order_on_screen(chat)
    order["preview"]["total"] = 686
    words = aloud(chat, order=order)
    assert "The total is 686 rupees." in words and "343" not in words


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
    assert words == "Order placed, 1 Mysore Masala Dosa, 343 rupees."


def test_a_link_and_an_address_in_the_words_of_the_ai_are_left_out(server):
    chat = open_chat(server)
    page = chat.page()
    text = f"I note *{HOME.lower()}*. See https://example.com/a?b=1 or [the menu](/menu)."
    text += " It is ₹2,000, not ₹200."
    page["messages"].append(message(text, steps=["Looked"]))
    assert (
        aloud(chat, page)
        == "I note your address. See or the menu. It is 2000 rupees, not 200 rupees."
    )


def test_a_hinglish_answer_is_read_in_hinglish(server, play):
    chat = open_chat(server, address_text=HOME)
    order_one_dosa(chat, play)
    order = order_on_screen(chat)
    words = aloud(chat, order=order)
    assert f"Total {order['preview']['total']} rupees hai." in words
    assert words.endswith("Order karne ke liye button dabaiye.")


def test_the_note_about_the_kitchen_is_never_read(server, play):
    """It stays on the screen, and so does "No listed peanut." A question is read."""
    chat = open_chat(server, address_text=HOME, allergies=[])
    ask(chat, play, "something spicy, no peanuts", look(spice_min=4))
    assert ALLERGEN_NOTE in " ".join(shown_page(chat)["notes"])
    words = aloud(chat)
    assert "No listed" not in words and words.endswith("Should I save it?")
    assert "allergen list" not in words and "kitchen" not in words


def test_the_note_is_not_read_beside_an_order_either(server, play):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    with_preview(chat, play)
    order = order_on_screen(chat)
    assert ALLERGEN_NOTE in " ".join(order["preview"]["notes"])
    words = aloud(chat, order=order)
    assert "listed" not in words and "kitchen" not in words and "restaurant's" not in words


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
    assert "Listed nahi hai" not in words
    assert "kitchen" not in words and "allergen list" not in words


# The server and the page make the same words: aloud() compares them in each test


@pytest.mark.parametrize("start", NO_AI)
def test_without_an_ai_the_short_words_of_the_page_are_read(server, start):
    page = open_chat(server).page()
    page["messages"].append(message(f"{start} for today. Something long."))
    assert aloud(None, page) == NO_AI[start].replace("1:30", "1 30")


@pytest.mark.parametrize(
    "wishes",
    [
        {"query": "chocolate brownie"},
        {"query": "egg biryani"},
        {"query": "rasmalai", "restaurant_name": "Urban Kitchen"},
        {"prefer": "quick", "max_price": 250},
        {"prefer": "cheapest"},
        {"query": "sushi"},
        {"query": "peanut chikki"},
        {"spice_min": 5, "max_price": 60},
    ],
)
@pytest.mark.parametrize("words", ["find it", "yeh dikhao"])
def test_every_kind_of_answer_is_the_same_on_both_sides(server, play, wishes, words):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"], diet="nonveg")
    ask(chat, play, words, look(**wishes))
    assert aloud(chat)
    ask(chat, play, "and more", look(last="more"))
    assert aloud(chat)


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Removed: Mild\nWhat now?", "What now?"),
        ("Got it. Which food? You can add a price.", "Got it. Which food? You can add a price."),
        ("Leave out soy.\nShould I save it?", "Leave out soy. Should I save it?"),
        ("Go to 77 secret street, not 177 Secret Street.", "Go to your address, not 177 Secret"),
    ],
)
def test_other_forms_of_an_answer(server, text, words):
    page = open_chat(server).page()
    page["messages"].append(message(text))
    page["choices"] = ["Mild", "Sweet"]
    assert aloud(None, page).startswith(words)


def test_nothing_is_read_before_an_answer_is_there(server):
    page = open_chat(server).page()
    assert aloud(None, page) == ""
    page["messages"].append(message("hello", role="user"))
    assert aloud(None, page) == ""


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


# The same in English letters: that is how our own listening writes them


def test_a_misheard_allergy_is_asked_about_before_any_dish_shows(server, play):
    chat = open_chat(server, allergies=[])
    ai = play(FakeAI(look(spice_min=4)))
    send(chat, "Something spicy, no glooten.", "spoken")
    page = chat.page()
    assert text_of(chat).startswith("This word is new to me: glooten.")
    assert "Gluten" in page["choices"] and page["offered"] == [] and ai.requests == []
    play(FakeAI(look(spice_min=4)))
    send(chat, "Gluten", "tapped")
    assert chat.browser.get("/api/cart").json()["avoid_allergens"] == ["gluten"]


def test_a_spoken_price_in_words_is_a_limit(server, play):
    chat = open_chat(server, address_text=HOME)
    play(FakeAI(look(spice_min=4)))  # this AI ignores the price
    send(chat, "Kuch teekha dikhao, dhai sau ke andar.", "spoken")
    offered = chat.page()["offered"]
    assert offered and all(dish["price"] <= 250 for dish in offered)


@pytest.mark.parametrize("words", ["Haan, order kar do.", "Yes, please."])
def test_a_spoken_yes_in_english_letters_asks_for_a_tap(server, play, words):
    chat = open_chat(server, address_text=HOME)
    with_preview(chat, play)
    assert is_yes(chat, words)
    send(chat, words, "spoken")
    assert count_orders(chat) == 0
    send(chat, words, "typed")  # after a tap on Send
    assert count_orders(chat) == 1
