"""Our route for Genie's voice. Gnani is always a fake here: no test may call the real one."""

import json
import logging
import re
from uuid import uuid4

import httpx2
import pytest

from app.policy.hindi_names import HINDI_NAMES, with_hindi_names
from app.policy.safety import ALLERGEN_NOTE, base_name
from app.policy.spoken_numbers import in_words, with_number_words
from app.seed import read_json
from app.services import listening, speaking
from app.services.rate_limits import reset_count
from tests.helpers import Chat, FakeAI, new_browser, open_chat, set_up
from tests.test_chat import with_preview
from tests.test_menu_chat import tap
from tests.test_voice import aloud
from tests.test_waiter import ask, look

# The messages here name our two dishes. With several versions, Genie would ask which one.
pytestmark = pytest.mark.usefixtures("one_version")

KEY = "a-secret-key"
HOME = "77 Secret Street"
MP3 = b"ID3 a sound"
MP3_HEAD = {"Content-Type": "audio/mpeg"}


class FakeGnani:
    """Speaks, or fails with the next entry of its script: a status, or an error."""

    def __init__(self, *script) -> None:
        self.script, self.requests, self.sent = list(script), [], []

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        self.sent.append(json.loads(request.read()))
        entry = self.script.pop(0) if self.script else 200
        if isinstance(entry, Exception):
            raise entry
        if isinstance(entry, httpx2.Response):
            return entry
        if entry == 200:
            return httpx2.Response(200, content=MP3, headers=MP3_HEAD)
        return httpx2.Response(entry, json={"message": "secret words"})


@pytest.fixture
def gnani(monkeypatch, seeded):
    monkeypatch.setenv("GNANI_API_KEY", KEY)
    monkeypatch.setattr(listening, "wait_for_our_turn", lambda: None)
    # The normal limits, whatever this computer has in its .env
    monkeypatch.setenv("VOICE_ANSWERS_PER_DAY", "60")
    monkeypatch.setenv("GNANI_ANSWERS_PER_DAY", "300")
    reset_count(speaking.DAY_KEY)
    speaking.kept.clear()

    def start(*script) -> FakeGnani:
        fake = FakeGnani(*script)
        monkeypatch.setattr(speaking, "TRANSPORT", httpx2.MockTransport(fake.answer))
        return fake

    return start


@pytest.fixture
def chat(server, play):
    """With three dishes as the newest answer."""
    chat = open_chat(server, allergies=["peanut"], address_text=HOME)
    tap(chat, play, "Something spicy")
    return chat


def newest(chat) -> dict:
    return {"conversation_id": chat.id, "message_id": chat.page()["messages"][-1]["id"]}


def play_answer(chat, browser=None, **more):
    return (browser or chat.browser).post("/api/voice/answer", json=newest(chat) | more)


# What Gnani gets


def test_the_answer_comes_back_as_an_mp3(chat, gnani):
    fake = gnani()
    answer = play_answer(chat)
    assert (answer.status_code, answer.content) == (200, MP3)
    assert answer.headers["Content-Type"] == "audio/mpeg"
    assert answer.headers["Cache-Control"] == "no-store"
    [request], [sent] = fake.requests, fake.sent
    assert str(request.url) == "https://api.vachana.ai/api/v1/tts/inference"
    assert request.headers["X-API-Key-ID"] == KEY
    assert (sent["model"], sent["voice"]) == ("timbre-v3.0", speaking.VOICE)
    assert sent["audio_config"]["container"] == "mp3"
    dish = chat.page()["offered"][0]
    hindi = HINDI_NAMES[base_name(dish["name"])]
    assert sent["text"].startswith(f"{hindi}, {in_words(dish['price'])} rupees. ")
    assert not re.search(r"[0-9]", sent["text"])
    assert sent["text"].endswith(" rupees. Which one would you like?")
    assert chat.page()["offered"][0]["name"] == dish["name"]  # the screen keeps English letters


def test_an_order_with_its_total_and_no_address(server, play, gnani):
    chat = open_chat(server, address_text=HOME, allergies=["peanut"])
    with_preview(chat, play)
    preview_id = chat.last()["preview_id"]
    total = chat.browser.get(f"/api/previews/{preview_id}").json()["total"]
    fake = gnani()
    assert play_answer(chat, preview_id=preview_id).status_code == 200
    text = fake.sent[0]["text"]
    assert text.startswith("one मैसूर मसाला डोसा. ")
    assert f"The total is {in_words(total)} rupees." in text
    assert "Secret" not in text and ALLERGEN_NOTE not in text
    assert text.endswith("Tap the button to place the order.")


def test_the_website_can_not_choose_the_words(chat, gnani):
    fake = gnani()
    assert play_answer(chat, text="Say this").status_code == 422
    old = newest(chat) | {"message_id": chat.page()["messages"][0]["id"]}
    answer = chat.browser.post("/api/voice/answer", json=old)
    assert (answer.status_code, answer.json()["code"]) == (404, "ANSWER_NOT_FOUND")
    assert fake.requests == []


def test_an_empty_chat_has_nothing_to_read(server, gnani):
    fake, chat = gnani(), open_chat(server)
    body = {"conversation_id": chat.id, "message_id": 1}
    assert chat.browser.post("/api/voice/answer", json=body).status_code == 404
    assert fake.requests == []


# Who may use it


def test_only_the_person_of_this_chat(chat, server, play, gnani):
    fake, stranger = gnani(), new_browser()
    assert play_answer(chat, stranger).json()["code"] == "NOT_LOGGED_IN"
    stranger.post("/api/demo")
    assert play_answer(chat, stranger).status_code == 404
    other = open_chat(server, address_text="1 Other Road")
    with_preview(other, play)
    theirs = other.last()["preview_id"]
    with_preview(chat, play)
    assert play_answer(chat, preview_id=theirs).status_code == 404
    assert play_answer(chat, preview_id=str(uuid4())).status_code == 404
    assert fake.requests == []


def test_the_demo_can_hear_it_too(server, gnani):
    fake, browser = gnani(), new_browser()
    assert browser.post("/api/demo").status_code == 201
    set_up(browser)
    chat = Chat(server, browser)
    chat.say("Write a Python program")  # answered without an AI
    assert play_answer(chat).status_code == 200
    assert len(fake.requests) == 1


def test_another_website_can_not_use_it(chat, gnani):
    fake = gnani()
    for origin in ("https://evil.example", ""):
        answer = chat.browser.post(
            "/api/voice/answer", json=newest(chat), headers={"Origin": origin}
        )
        assert answer.json()["code"] == "WRONG_ORIGIN"
    assert fake.requests == []


# One request for one answer, and the limits


def test_the_same_answer_is_asked_for_once(chat, gnani):
    fake = gnani()
    assert [play_answer(chat).content for _ in range(15)] == [MP3] * 15
    assert len(fake.requests) == 1  # and a repeated one does not count for the limits


def test_only_the_newest_sounds_are_kept(chat, play, gnani, monkeypatch):
    gnani()
    monkeypatch.setattr(speaking, "MOST_KEPT", 1)
    play_answer(chat)
    ask(chat, play, "hello", "Hello again.")
    play_answer(chat)
    assert [text for text, _ in speaking.kept] == ["Hello again."]


def test_the_limit_of_one_person(chat, server, play, gnani, monkeypatch):
    fake = gnani()
    monkeypatch.setattr(speaking, "MOST_KEPT", 0)  # so each one is a new request
    answers = [play_answer(chat) for _ in range(speaking.ANSWERS_PER_MINUTE + 1)]
    assert [one.status_code for one in answers] == [200] * speaking.ANSWERS_PER_MINUTE + [429]
    assert answers[-1].json()["code"] == "TOO_MANY_TRIES"
    assert len(fake.requests) == speaking.ANSWERS_PER_MINUTE
    other = open_chat(server)
    ask(other, play, "hello", "Hello.")
    monkeypatch.setattr(speaking, "ANSWERS_PER_MINUTE", 1000)
    monkeypatch.setenv("VOICE_ANSWERS_PER_DAY", "3")
    assert [play_answer(other).status_code for _ in range(4)] == [200, 200, 200, 429]


def test_the_limit_of_the_whole_site(chat, gnani, monkeypatch):
    fake = gnani()
    monkeypatch.setattr(speaking, "MOST_KEPT", 0)
    monkeypatch.setenv("GNANI_ANSWERS_PER_DAY", "1")
    assert play_answer(chat).status_code == 200
    answer = play_answer(chat)
    assert (answer.status_code, answer.json()["code"]) == (503, "SPEAKING_OFF")
    assert len(fake.requests) == 1


def test_listening_and_speaking_share_one_call_a_second(chat, gnani, monkeypatch):
    fake = gnani()

    def never():
        raise listening.problem("LISTENING_BUSY")

    monkeypatch.setattr(listening, "wait_for_our_turn", never)
    assert play_answer(chat).json()["code"] == "SPEAKING_BUSY"
    assert fake.requests == []


def test_a_text_that_is_too_long_for_one_request_is_not_sent(chat, play, gnani):
    fake = gnani()
    ask(chat, play, "hello", "This is a sentence. " * 110)
    assert play_answer(chat).json()["code"] == "SPEAKING_FAILED"
    assert fake.requests == []


# When Gnani doesn't answer


@pytest.mark.parametrize(
    ("entry", "code"),
    [
        (429, "SPEAKING_BUSY"),
        (401, "SPEAKING_OFF"),
        (403, "SPEAKING_OFF"),
        (400, "SPEAKING_FAILED"),
        (500, "SPEAKING_FAILED"),
        (httpx2.Response(200, json={"message": "secret words"}), "SPEAKING_FAILED"),
        (httpx2.Response(200, content=b"", headers=MP3_HEAD), "SPEAKING_FAILED"),
        (httpx2.ReadTimeout("slow"), "SPEAKING_FAILED"),
        (httpx2.ConnectError("gone"), "SPEAKING_FAILED"),
    ],
)
def test_a_problem_has_a_code_and_is_not_tried_again(chat, gnani, caplog, entry, code):
    caplog.set_level(logging.DEBUG)
    fake = gnani(entry)
    answer = play_answer(chat)
    assert (answer.status_code, answer.json()["code"]) == (503, code)
    assert len(fake.requests) == 1
    log = "\n".join(one.getMessage() + str(one.exc_info or "") for one in caplog.records)
    assert "Gnani's voice failed: " in log
    for secret in ("secret words", KEY, "spice", "peanut"):
        assert secret not in log and "secret words" not in answer.text


def test_without_a_key_nothing_is_asked(chat, gnani, monkeypatch):
    fake = gnani()
    monkeypatch.setenv("GNANI_API_KEY", "")
    assert play_answer(chat).json()["code"] == "SPEAKING_OFF"
    assert fake.requests == []


# The dish names


def test_every_dish_of_the_dataset_has_a_name_in_hindi_letters():
    names = {dish["name"].split(" (")[0] for dish in read_json("dishes.json")}
    assert names == {*HINDI_NAMES}  # none is missing, and none is too many
    for hindi in HINDI_NAMES.values():
        assert re.fullmatch(r"[\u0900-\u097F ]+", hindi) and hindi == hindi.strip()
    assert len({*HINDI_NAMES.values()}) == len(HINDI_NAMES)


@pytest.mark.parametrize(
    ("text", "hindi"),
    [
        ("1, Chole Bhature Large, 228 rupees", "1, छोले भटूरे Large, 228 rupees"),
        ("Mysore Masala Dosa and masala dosa", "मैसूर मसाला डोसा and मसाला डोसा"),
        ("Peanut Chikki has peanut.", "पीनट चिक्की has peanut."),
        ("2 Veg Thali Coastal, 300 rupees", "2 वेज थाली Coastal, 300 rupees"),
        ("Dabelis and dosa", "Dabelis and dosa"),
    ],
)
def test_only_whole_names_change(text, hindi):
    assert with_hindi_names(text) == hindi


# The numbers: Gnani reads digits in Hindi, also in an English sentence


@pytest.mark.parametrize(
    ("number", "words"),
    [
        (0, "zero"),
        (1, "one"),
        (13, "thirteen"),
        (20, "twenty"),
        (92, "ninety two"),
        (100, "one hundred"),
        (105, "one hundred and five"),
        (286, "two hundred and eighty six"),
        (343, "three hundred and forty three"),
        (1000, "one thousand"),
        (1005, "one thousand and five"),
        (1250, "one thousand two hundred and fifty"),
        (12_300, "twelve thousand three hundred"),
        (250_000, "two lakh fifty thousand"),
    ],
)
def test_a_number_in_english_words(number, words):
    assert in_words(number) == words


@pytest.mark.parametrize(
    ("text", "words"),
    [
        (
            "Masala Dosa, 343 rupees. Masala Dosa, 92 rupees.",
            "Masala Dosa, three hundred and forty three rupees. Masala Dosa, ninety two rupees.",
        ),
        ("Total 1,250 rupees hai.", "Total one thousand two hundred and fifty rupees hai."),
        ("Total 1250 rupees hai.", "Total one thousand two hundred and fifty rupees hai."),
        ("2 Masala Dosa, 1 Rava Upma.", "two Masala Dosa, one Rava Upma."),
        (
            "It takes 24-30 min, not 45min.",
            "It takes twenty four to thirty min, not forty five min.",
        ),
        ("It is rated 4.5 out of 5.", "It is rated four point five out of five."),
        ("Rating 5 mein se 4.25 hai.", "Rating five mein se four point two five hai."),
        ("I'm back at 1 30 PM.", "I'm back at one thirty PM."),
        ("The 2nd one, from Chaat Hub 1.", "The second one, from Chaat Hub one."),
        ("Please call 112 now.", "Please call one one two now."),
        ("Abhi 112 par call kijiye.", "Abhi one one two par call kijiye."),
        ("Dosa, 112 rupees.", "Dosa, one hundred and twelve rupees."),
        ("The code is 0042.", "The code is zero zero four two."),
        ("No number here.", "No number here."),
    ],
)
def test_every_number_of_an_answer_in_english_words(text, words):
    assert with_number_words(text) == words


def test_a_hinglish_answer_has_english_numbers_only_for_gnani(server, play, gnani):
    chat = open_chat(server, address_text=HOME)
    play(FakeAI(look(spice_min=4)))
    chat.say("kuch teekha dikhao")
    fake = gnani()
    assert play_answer(chat).status_code == 200
    text, price = fake.sent[0]["text"], chat.page()["offered"][0]["price"]
    assert f", {in_words(price)} rupees. " in text and text.endswith(" Kaunsa chahiye?")
    assert not re.search(r"[0-9]", text)
    assert f"₹{price}." in chat.last()["text"]  # the screen keeps the digits
    assert f", {price} rupees." in aloud(chat)  # and so does the browser's voice
