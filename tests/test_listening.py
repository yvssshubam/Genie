"""Our route for spoken words. Gnani is always a fake here: no test may call the real one."""

import io
import json
import logging
import wave
from pathlib import Path

import httpx2
import pytest

from app.services import listening
from app.services.rate_limits import reset_count
from tests.helpers import new_browser

KEY = "a-secret-key"
SOUND = {"Content-Type": "audio/wav"}


def clip(seconds: float = 1.0, rate: int = 16000, channels: int = 1, width: int = 2) -> bytes:
    file = io.BytesIO()
    with wave.open(file, "wb") as sound:
        sound.setnchannels(channels)
        sound.setsampwidth(width)
        sound.setframerate(rate)
        sound.writeframes(b"\x01" * (int(seconds * rate) * channels * width))
    return file.getvalue()


class FakeGnani:
    """Answers with the next entry of its script: a text, a status with a body, or an error."""

    def __init__(self, *script) -> None:
        self.script, self.requests = list(script), []

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append((request, request.read()))
        entry = self.script.pop(0)
        if isinstance(entry, Exception):
            raise entry
        if isinstance(entry, str):
            entry = (200, {"success": True, "request_id": "1", "transcript": entry})
        status, body = entry
        if isinstance(body, bytes):
            return httpx2.Response(status, content=body)
        return httpx2.Response(status, json=body)


@pytest.fixture
def gnani(monkeypatch, seeded):
    """gnani("Haan.") puts a fake in the place of Gnani. The waiting between two calls is off."""
    monkeypatch.setenv("GNANI_API_KEY", KEY)
    monkeypatch.setattr(listening, "wait_for_our_turn", lambda: None)
    # The normal limits, whatever this computer has in its .env
    monkeypatch.setenv("VOICE_CLIPS_PER_DAY", "60")
    monkeypatch.setenv("GNANI_CALLS_PER_DAY", "500")
    reset_count(listening.DAY_KEY)

    def start(*script) -> FakeGnani:
        fake = FakeGnani(*script)
        monkeypatch.setattr(listening, "TRANSPORT", httpx2.MockTransport(fake.answer))
        return fake

    return start


def speak(browser, sound: bytes | None = None, headers: dict = SOUND):
    content = clip() if sound is None else sound
    return browser.post("/api/voice/words", content=content, headers=headers)


def test_the_words_come_back_in_english_letters(browser, gnani):
    fake = gnani("Kuch teekha dikhao, teen sau ke andar.")
    answer = speak(browser)
    assert answer.status_code == 200
    assert answer.json() == {"text": "Kuch teekha dikhao, teen sau ke andar.", "is_cut": False}
    [(request, body)] = fake.requests
    assert str(request.url) == "https://api.vachana.ai/stt/v3"
    assert request.headers["X-API-Key-ID"] == KEY
    for name, value in {
        "model": "prisma-v3.0",
        "format": "transliterate",
        "language_code": "indic-auto",
    }.items():
        assert f'name="{name}"\r\n\r\n{value}\r\n'.encode() in body
    assert b'name="audio_file"; filename="speech.wav"' in body and clip() in body


def test_nothing_was_said(browser, gnani):
    gnani("")
    assert speak(browser).json() == {"text": "", "is_cut": False}


def test_words_that_gnani_cut_short_are_marked(browser, gnani):
    gnani((200, {"success": True, "transcript": "main peanut", "truncated": True}))
    assert speak(browser).json() == {"text": "main peanut", "is_cut": True}


# Who may use it


def test_only_a_logged_in_person_or_the_demo(browser, gnani):
    fake = gnani("Haan.", "Haan.")
    stranger = new_browser()
    assert speak(stranger).json()["code"] == "NOT_LOGGED_IN"
    assert fake.requests == []
    assert stranger.post("/api/demo").status_code < 300
    assert speak(stranger).status_code == 200
    assert speak(browser).status_code == 200


def test_another_website_can_not_use_it(browser, gnani):
    fake = gnani()
    for origin in ("https://evil.example", ""):
        assert speak(browser, headers=SOUND | {"Origin": origin}).json()["code"] == "WRONG_ORIGIN"
    assert fake.requests == []


@pytest.mark.parametrize(
    "sound",
    [
        b"",
        b"not a sound",
        b"RIFF" + b"\x00" * 100,
        clip(rate=8000),
        clip(channels=2),
        clip(width=1),
        clip()[:30],
    ],
)
def test_only_the_sound_that_our_page_makes(browser, gnani, sound):
    fake = gnani()
    answer = speak(browser, sound)
    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert fake.requests == []


def test_thirty_seconds_and_not_more(browser, gnani):
    fake = gnani("Haan.")
    assert speak(browser, clip(30)).status_code == 200
    answer = speak(browser, clip(30.1))
    assert (answer.status_code, answer.json()["code"]) == (413, "TOO_LONG")
    assert len(fake.requests) == 1


def test_a_big_body_is_not_read_to_its_end(browser, gnani):
    gnani()
    read = []

    def endless():
        for number in range(1000):
            read.append(number)
            yield b"\x00" * 100_000

    answer = browser.post("/api/voice/words", content=endless(), headers=SOUND)
    assert answer.json()["code"] == "TOO_LONG"


def test_a_click_is_not_worth_a_call(browser, gnani):
    fake = gnani()
    assert speak(browser, clip(0.05)).json() == {"text": "", "is_cut": False}
    assert fake.requests == []


# The limits


def test_the_limit_of_one_person(browser, gnani, monkeypatch):
    fake = gnani(*["Haan."] * 40)
    for _ in range(listening.CLIPS_PER_MINUTE):
        assert speak(browser).status_code == 200
    answer = speak(browser)
    assert (answer.status_code, answer.json()["code"]) == (429, "TOO_MANY_TRIES")
    assert len(fake.requests) == listening.CLIPS_PER_MINUTE
    other = new_browser()
    other.post("/api/demo")
    assert speak(other).status_code == 200  # only for this person
    monkeypatch.setattr(listening, "CLIPS_PER_MINUTE", 1000)
    monkeypatch.setenv("VOICE_CLIPS_PER_DAY", "3")
    assert [speak(other).status_code for _ in range(3)] == [200, 200, 429]


def test_the_limit_of_the_whole_site(browser, gnani, monkeypatch):
    fake = gnani("Haan.", "Haan.")
    monkeypatch.setenv("GNANI_CALLS_PER_DAY", "1")
    assert speak(browser).status_code == 200
    answer = speak(browser)
    assert (answer.status_code, answer.json()["code"]) == (503, "LISTENING_OFF")
    assert len(fake.requests) == 1


def test_one_call_a_second_for_all_together(seeded, monkeypatch):
    waits = []
    monkeypatch.setattr(listening, "sleep", waits.append)
    monkeypatch.setattr(listening, "OUR_TURN_KEY", listening.hash_key("turn", str(id(waits))))
    listening.wait_for_our_turn()
    assert waits == []
    with pytest.raises(listening.AppError) as problem:
        listening.wait_for_our_turn()  # this clock stands still, so our turn never comes
    assert problem.value.code == "LISTENING_BUSY" and 1.1 < sum(waits) < 4


# When Gnani doesn't answer


def error(kind: str) -> dict:
    return {"success": False, "error": {"type": kind, "message": "secret words"}}


@pytest.mark.parametrize(
    ("entry", "code"),
    [
        ((429, {"detail": {"error_code": "RATE_LIMITED"}}), "LISTENING_BUSY"),
        ((401, {"detail": {"error_code": "INVALID_API_KEY"}}), "LISTENING_OFF"),
        ((402, {}), "LISTENING_OFF"),
        ((403, error("FORBIDDEN")), "LISTENING_OFF"),
        ((400, error("INVALID_FORMAT")), "LISTENING_FAILED"),
        ((500, error("INTERNAL_SERVER_ERROR")), "LISTENING_FAILED"),
        ((504, {"error": "Gateway Timeout", "code": "UPSTREAM_TIMEOUT"}), "LISTENING_FAILED"),
        ((200, b"<html>"), "LISTENING_FAILED"),
        ((200, error("ODD")), "LISTENING_FAILED"),
        ((200, ["odd"]), "LISTENING_FAILED"),
        ((200, {"success": True, "transcript": None}), "LISTENING_FAILED"),
        (httpx2.ReadTimeout("slow"), "LISTENING_FAILED"),
        (httpx2.ConnectError("gone"), "LISTENING_FAILED"),
    ],
)
def test_a_problem_has_a_code_and_is_not_tried_again(browser, gnani, entry, code):
    fake = gnani(entry)
    answer = speak(browser)
    assert (answer.status_code, answer.json()["code"]) == (503, code)
    assert len(fake.requests) == 1
    assert "secret" not in answer.text


def test_without_a_key_nothing_is_asked(browser, gnani, monkeypatch):
    fake = gnani()
    monkeypatch.setenv("GNANI_API_KEY", "")
    answer = speak(browser)
    assert (answer.status_code, answer.json()["code"]) == (503, "LISTENING_OFF")
    assert fake.requests == []


def test_the_log_has_no_sound_no_words_and_no_key(browser, gnani, caplog):
    caplog.set_level(logging.DEBUG)
    gnani("Mujhe peanut se allergy hai", (500, error("INTERNAL_SERVER_ERROR")), (200, b"<html>"))
    for _ in range(3):
        speak(browser)
    log = "\n".join(record.getMessage() + str(record.exc_info or "") for record in caplog.records)
    assert "Gnani failed: 500" in log
    for secret in ("peanut", KEY, "secret words", "RIFF", "\\x01\\x01", "<html>"):
        assert secret not in log


def test_the_key_is_named_only_on_the_server():
    web = Path("web/src")
    text = "".join(
        one.read_text("utf-8") for one in web.rglob("*") if one.suffix in (".js", ".jsx")
    )
    assert "GNANI_API_KEY" not in text and "vachana" not in text
    assert "GNANI_API_KEY" not in json.dumps(json.loads(Path("vercel.json").read_text("utf-8")))
