"""What the menu shows while Genie answers: the words sentence by sentence, and every step.

The real answer of our server goes through the website's own code, which Node runs here. Only the AI
is a fake.
"""

import json
import re
import subprocess
from pathlib import Path

import pytest

from app.genie import stream
from tests.helpers import FakeAI, open_chat
from tests.test_chat import ADD, PREVIEW, with_preview
from tests.test_chat_pages import shown_page
from tests.test_waiter import look

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

WEB = Path(__file__).parent.parent / "web"
READ = """
import { talk } from './menu/talk.js'
import { liveAnswer, stepsLabel } from './chat/pageFromChat.js'
let body = ''
for await (const part of process.stdin) body += part
const headers = { 'Content-Type': 'text/event-stream' }
globalThis.fetch = async () => new Response(body, { headers })
const seen = []
const onMessage = (one) => seen.push(liveAnswer(one))
await talk({ conversationId: 'c', text: 'hi', how: 'typed', onMessage, onCart: () => {} })
console.log(JSON.stringify(seen.map((one) => ({ ...one, label: stepsLabel(one.steps) }))))
"""
SPICY = look(spice_min=4)

needs_packages = pytest.mark.skipif(
    not (WEB / "node_modules" / "ai").exists(), reason="run npm ci in web first"
)


def shown_live(answer: str) -> list[dict]:
    """What the talk box showed, one entry for each piece that came in."""
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", READ],
        input=answer,
        capture_output=True,
        cwd=WEB / "src",
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def without_repeats(values: list) -> list:
    return [one for index, one in enumerate(values) if index == 0 or one != values[index - 1]]


@needs_packages
def test_the_words_come_sentence_by_sentence(server, play):
    chat = open_chat(server)
    play(FakeAI("Spice goes from 0 to 5. Mild is 1 or 2. Hot is 4 or 5."))
    seen = shown_live(chat.say("tell me about the spice levels of your food"))
    lines = [line for line in without_repeats([one["line"] for one in seen]) if line]
    assert lines == [
        "Spice goes from 0 to 5.",
        "Spice goes from 0 to 5. Mild is 1 or 2.",
        "Spice goes from 0 to 5. Mild is 1 or 2. Hot is 4 or 5.",
    ]
    assert shown_page(chat)["line"] == lines[-1]  # nothing jumps when the saved answer comes


@needs_packages
def test_every_step_shows_and_the_newest_is_last(server, play):
    chat = open_chat(server)
    play(FakeAI([("view_cart", {})], ADD, PREVIEW))
    seen = shown_live(chat.say("a mysore masala dosa please"))
    steps = without_repeats([one["steps"] for one in seen])
    assert ["Looking at your cart..."] in steps  # while it runs
    assert ["Looked at your cart: 0 items, ₹0", "Changing your cart..."] in steps
    assert steps[-1] == chat.last()["steps"] == shown_page(chat)["steps"]
    assert steps[-1][-1] == "Checked your order: ₹343"
    assert seen[-1]["line"] == ""  # the checkout page asks for the yes, not the talk box
    assert seen[-1]["label"] == "See what I did"


@needs_packages
def test_dishes_are_not_read_out_as_words(server, play):
    chat = open_chat(server)
    play(FakeAI(SPICY))
    last = shown_live(chat.say("something spicy please"))[-1]
    assert last["line"].startswith("Here are 3 dishes that fit")
    assert "₹" not in last["line"]
    assert last["label"] == "See how I found these"
    assert last["line"] == shown_page(chat)["line"]


@needs_packages
def test_no_free_ai_uses_the_words_of_the_menu(server, play, monkeypatch):
    chat = open_chat(server)
    monkeypatch.setattr(stream, "why_no_ai", lambda: stream.USED_UP)
    last = shown_live(chat.say("something nice for my evening"))[-1]
    assert (
        last["line"]
        == shown_page(chat)["line"]
        == "I’ve used up today’s free AI. I’m back at 1:30 PM."
    )


def test_a_reload_keeps_the_steps_of_each_answer(server, play):
    chat = open_chat(server)
    play(FakeAI(SPICY, "You are welcome."))
    chat.say("something spicy please")
    chat.say("thanks for the food tips")
    steps = [one["steps"] for one in chat.messages() if one["role"] == "genie"]
    assert steps[-2:] == [["Searched the menus: found 3 dishes for you"], []]
    assert shown_page(chat)["steps"] == []  # only those of the newest answer stand beside it


def test_an_order_has_no_steps(server, play):
    chat = open_chat(server)
    with_preview(chat, play)
    chat.say("yes")
    page = shown_page(chat)
    assert (page["show"], page["steps"]) == ("status", [])


def test_a_step_never_shows_an_address_an_id_or_a_token(server, play):
    chat = open_chat(server, address_text="77 Secret Street", allergies=["peanut"])
    answers = []
    play(FakeAI(SPICY, [("get_menu", {"restaurant_id": "R001"})], ADD, PREVIEW))
    answers.append(chat.say("something spicy please"))
    answers.append(chat.say("what else do they cook?"))
    chat.say("yes")
    calls = [("track_order", {"order_id": "wrong"}), ("add_to_cart", {"dish_id": "wrong"})]
    play(FakeAI(calls, "Sorry."))
    answers.append(chat.say("is the food of my last order cooked?"))
    lines = [line for one in chat.messages() for line in one["steps"] or []]
    for answer in answers:
        events = [json.loads(one[6:]) for one in answer.split("\n\n") if one[6:7] == "{"]
        lines += [one["data"]["line"] for one in events if one["type"] == "data-step"]
    assert len(lines) > 8
    for line in lines:
        assert "Secret Street" not in line and "twg_" not in line and "{" not in line, line
        assert not re.search(r"\b[DR]\d{3,}\b|[0-9a-f]{8}-[0-9a-f]{4}|_", line), line
