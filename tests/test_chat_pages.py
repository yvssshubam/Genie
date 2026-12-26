"""Which page the menu shows after each kind of answer. The chats are real: only the AI is a fake.

The function under test is JavaScript, because it runs in the browser. Node runs it here.
"""

import json
import subprocess
from pathlib import Path

import pytest

from app.genie import stream
from tests.helpers import FakeAI, open_chat
from tests.test_chat import with_preview
from tests.test_menu_chat import tap
from tests.test_waiter import ask, look

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

CHAT = Path(__file__).parent.parent / "web" / "src" / "chat"
READ = """
import { pageFromChat } from './pageFromChat.js'
let text = ''
for await (const part of process.stdin) text += part
console.log(JSON.stringify(pageFromChat(JSON.parse(text))))
"""


def shown_page(chat) -> dict:
    """The page of the menu, from the same answer that the browser gets."""
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", READ],
        input=json.dumps(chat.page()),
        capture_output=True,
        cwd=CHAT,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_nothing_yet_shows_the_menu(server):
    page = shown_page(open_chat(server))
    assert (page["show"], page["line"], page["dishes"]) == ("menu", None, [])


def test_dishes_show_the_dishes_with_their_ids(server, play):
    chat = open_chat(server, allergies=["peanut"])
    tap(chat, play, "Something spicy")
    page = shown_page(chat)
    assert page["show"] == "dishes"
    assert page["question"] is None and page["suggestions"] is None
    assert page["line"].startswith("Here are 3 dishes that fit")
    assert page["notes"][0].startswith("No listed peanut.")
    offered = chat.page()["offered"]
    assert [dish["id"] for dish in page["dishes"]] == [dish["dish_id"] for dish in offered]
    for dish in page["dishes"]:
        assert dish["spice"] >= 4 and dish["minutes"] > 0 and 0 < dish["rating"] <= 5
        assert dish["restaurant"] and dish["cuisine"] and dish["price"] > 0


def test_a_question_with_buttons_grows_the_talk_box(server, play):
    chat = open_chat(server)
    ask(chat, play, "I'm hungry", look())
    page = shown_page(chat)
    assert page["show"] == "menu"
    assert page["question"].endswith("?") and page["said"] == "I'm hungry"
    assert page["choices"] == chat.page()["choices"] != []


def test_a_question_after_dishes_leaves_the_old_ones(server, play):
    """The old dishes are not on offer any more, so they can't be added by mistake."""
    chat = open_chat(server)
    tap(chat, play, "Something spicy")
    ask(chat, play, "suggest something light", look(feeling="light"))
    page = shown_page(chat)
    offered = [dish["dish_id"] for dish in chat.page()["offered"]]
    assert [dish["id"] for dish in page["dishes"]] == offered


def test_only_words_keep_the_dishes_on_the_page(server, play):
    chat = open_chat(server)
    tap(chat, play, "Something spicy")
    dishes = shown_page(chat)["dishes"]
    play(FakeAI("Both are from Bengaluru."))
    chat.say("where are they from?")
    page = shown_page(chat)
    assert (page["show"], page["line"]) == ("dishes", "Both are from Bengaluru.")
    assert page["dishes"] == dishes


def test_a_preview_shows_the_checkout(server, play):
    chat = open_chat(server)
    with_preview(chat, play)
    page, last = shown_page(chat), chat.last()
    assert (page["show"], page["line"]) == ("checkout", None)
    preview = {"id": last["preview_id"], "messageId": last["id"], "asksAgain": False}
    assert page["preview"] == preview


def test_the_checkout_says_what_is_new(server, play):
    chat = open_chat(server, budget=500)
    with_preview(chat, play)
    ask(chat, play, "make it two")
    page = shown_page(chat)
    assert page["line"].startswith("That's 2 Mysore Masala Dosa now.")
    assert "This order is above your budget of ₹500." in page["line"]
    chat.confirm(chat.last()["id"])
    page = shown_page(chat)
    assert page["preview"]["asksAgain"] is True
    assert page["line"] == "This order is above your budget of ₹500."


def test_a_missing_address_is_asked_on_the_checkout(server, play):
    chat = open_chat(server, address_text="")
    with_preview(chat, play)
    assert shown_page(chat)["line"] == "Where should we deliver?"


def test_a_placed_order_shows_its_status(server, play):
    chat = open_chat(server)
    with_preview(chat, play)
    chat.say("yes")
    page = shown_page(chat)
    assert (page["show"], page["orderId"]) == ("status", chat.last()["order_id"])
    assert page["dishes"] == []


def test_the_allergy_question_covers_no_dish(server, play):
    """The page has its own small line with the two buttons, so the talk box doesn't grow."""
    chat = open_chat(server)
    ask(chat, play, "something spicy, no soy please", look(spice_min=4))
    page = shown_page(chat)
    assert page["question"] is None and page["choices"] == []
    assert page["line"].startswith("Here are 3 dishes that fit")
    asked = "You mentioned soy, which isn't in your food rules. Should I save it?"
    assert page["asksToSave"] == asked and chat.page()["allergy_question"] == ["soy"]
    assert page["show"] == "dishes" and len(page["dishes"]) == 3
    assert not any("Should I save" in note for note in page["notes"])
    body = {"conversation_id": chat.id, "allergens": ["soy"], "answer": "save"}
    chat.browser.post("/api/chat/allergy", json=body)
    assert shown_page(chat)["asksToSave"] is None and chat.page()["allergy_question"] == []


def test_the_question_beside_the_ais_own_words(server, play):
    chat = open_chat(server)
    ask(chat, play, "I can't eat soy", "Thanks for telling me.")
    assert shown_page(chat)["line"] == "Thanks for telling me."


@pytest.mark.parametrize("words", ["Save to my food rules", "save it"])
def test_a_typed_answer_keeps_the_two_buttons_on_the_page(server, play, words):
    chat = open_chat(server)
    ask(chat, play, "something spicy, no soy", look(spice_min=4))
    play(FakeAI())
    chat.say(words)
    page = shown_page(chat)
    assert "please tap one of the two buttons" in page["line"] and page["question"] is None
    assert chat.page()["allergy_question"] == ["soy"] and len(page["dishes"]) == 3


def test_a_refused_dish_says_why_and_shows_the_others(server, play):
    chat = open_chat(server, allergies=["peanut"])
    ask(chat, play, "peanut chikki", look(query="peanut chikki"))
    page = shown_page(chat)
    assert page["line"].startswith("Peanut Chikki has peanut, so I can't offer it.")
    if page["dishes"]:
        assert page["show"] == "dishes"
    else:
        assert page["question"] and page["choices"]


def test_the_usual_budget_is_said(server, play):
    chat = open_chat(server, budget=400)
    ask(chat, play, "something spicy", look(spice_min=4))
    assert any("your usual budget of ₹400" in note for note in shown_page(chat)["notes"])


@pytest.mark.parametrize(
    ("words", "why"),
    [(stream.USED_UP, "used_up"), (stream.BUSY, "busy"), (stream.NO_KEY, "no_key")],
)
def test_no_ai_has_its_own_short_words(server, play, monkeypatch, words, why):
    chat = open_chat(server)
    tap(chat, play, "Something spicy")
    monkeypatch.setattr(stream, "why_no_ai", lambda: words)
    chat.say("hello")
    page = shown_page(chat)
    assert page["noAi"] == why and len(page["line"]) < 60
    assert page["show"] == "dishes"


def test_a_failed_answer_shows_our_words(server, play):
    chat = open_chat(server)
    play(FakeAI(*[[("view_cart", {})]] * 30))
    chat.say("hello")
    assert shown_page(chat)["line"] == stream.FAILED


def test_the_page_asks_which_version(server, play):
    """The Add buttons alone don't say that they have to choose."""
    chat = open_chat(server)
    ask(chat, play, "one rava upma from Chaat Hub 1", [("add_to_cart", {"dish_id": "D0003"})])
    page = shown_page(chat)
    assert page["line"] == "Chaat Hub 1 has more than one version. Which one would you like?"
    assert [(dish["price"], dish["spice"]) for dish in page["dishes"]] == [
        (343, 1),
        (286, 1),
        (228, 2),
    ]


def test_the_page_says_that_the_dish_is_not_there(server, play):
    chat = open_chat(server)
    search = look(True, query="masala dosa")
    ask(chat, play, "one masala dosa from Dosa Junction 7", search)
    assert shown_page(chat)["line"] == (
        "There is no Masala Dosa at Dosa Junction 7. These restaurants have it"
    )
