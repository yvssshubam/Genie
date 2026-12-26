"""Speech to text with Gnani (Prisma v3). Only our server calls it, so its key stays here.

The sound and the words are never saved and never logged. Each clip is sent at most once: when it
fails, the page says so, and the next try uses the browser's own listening.
"""

import io
import logging
import wave
from datetime import timedelta
from time import sleep
from typing import NamedTuple
from uuid import UUID

import httpx2

from app.config import gnani_calls_per_day, gnani_key, voice_clips_per_day
from app.services.errors import AppError, TooManyTries
from app.services.rate_limits import count_try, hash_key

logger = logging.getLogger("twiggy.voice")

URL = "https://api.vachana.ai/stt/v3"
FIELDS = {
    "model": "prisma-v3.0",
    "language_code": "indic-auto",  # Gnani hears by itself which language it is
    "format": "transliterate",  # Hindi in English letters, and not translated
}
TIMEOUT = httpx2.Timeout(8, connect=3)  # seconds. Gnani itself gives up after 5
TRANSPORT: httpx2.BaseTransport | None = None  # tests put a fake here

# The sound that our page makes: 16,000 numbers a second, 2 bytes each, one channel.
RATE, BYTES = 16_000, 2
LONGEST, SHORTEST = 30, 0.1  # seconds, Gnani's own limits
LARGEST_CLIP = LONGEST * RATE * BYTES + 1000  # bytes. The rest is for the head of the file

CLIPS_PER_MINUTE = 10  # of one person
DAY_KEY = hash_key("gnani-day")
# Gnani allows one request a second for our whole account, also when several people speak.
OUR_TURN_KEY = hash_key("gnani-turn")
BETWEEN_CALLS = timedelta(seconds=1.1)
WAIT, WAITS = 0.3, 8  # seconds, and how often


class Heard(NamedTuple):
    text: str  # "": nobody said anything
    is_cut: bool  # the end is missing


def too_long() -> AppError:
    return AppError(413, "TOO_LONG", "Please speak for 30 seconds at most.")


def problem(code: str) -> AppError:
    return AppError(503, code, "I can't listen right now. Please type.")


def write_down(user_id: UUID, clip: bytes) -> Heard:
    """The words of one spoken message."""
    seconds = length_of(clip)
    key = gnani_key()
    if not key:
        raise problem("LISTENING_OFF")
    if seconds < SHORTEST:
        return Heard("", False)
    count_try(hash_key("voice", str(user_id)), CLIPS_PER_MINUTE, timedelta(minutes=1))
    count_try(hash_key("voice-day", str(user_id)), voice_clips_per_day(), timedelta(days=1))
    wait_for_our_turn()
    try:
        count_try(DAY_KEY, gnani_calls_per_day(), timedelta(days=1))
    except TooManyTries:
        logger.warning("The Gnani calls of today are used up")
        raise problem("LISTENING_OFF") from None
    return ask_gnani(key, clip)


def length_of(clip: bytes) -> float:
    """In seconds. Refuses everything that our page doesn't make."""
    try:
        with wave.open(io.BytesIO(clip)) as sound:
            shape = sound.getframerate(), sound.getsampwidth(), sound.getnchannels()
            frames = len(sound.readframes(sound.getnframes())) // BYTES  # what is really there
    except (wave.Error, EOFError):
        shape, frames = None, 0
    if shape != (RATE, BYTES, 1):
        raise AppError(422, "INVALID_INPUT", "This is not a sound that we can read.")
    if frames > LONGEST * RATE:
        raise too_long()
    return frames / RATE


def wait_for_our_turn() -> None:
    for _ in range(WAITS):
        try:
            return count_try(OUR_TURN_KEY, 1, BETWEEN_CALLS)
        except TooManyTries:
            sleep(WAIT)
    raise problem("LISTENING_BUSY")


def ask_gnani(key: str, clip: bytes) -> Heard:
    try:
        with httpx2.Client(timeout=TIMEOUT, transport=TRANSPORT) as client:
            answer = client.post(
                URL,
                headers={"X-API-Key-ID": key},
                data=FIELDS,
                files={"audio_file": ("speech.wav", clip, "audio/wav")},
            )
        body = answer.json() if answer.status_code == 200 else None
    except httpx2.HTTPError as error:
        reason, code = type(error).__name__, "LISTENING_FAILED"
    except ValueError:
        reason, code = "no JSON", "LISTENING_FAILED"
    else:
        text = body.get("transcript") if isinstance(body, dict) else None
        if isinstance(text, str):
            return Heard(" ".join(text.split()), body.get("truncated") is True)
        reason = str(answer.status_code)
        # A wrong key or an empty account doesn't get better with the next try.
        codes = {429: "LISTENING_BUSY"} | dict.fromkeys((401, 402, 403), "LISTENING_OFF")
        code = codes.get(answer.status_code, "LISTENING_FAILED")
    logger.warning("Gnani failed: %s", reason)  # never its answer: it can hold the words
    raise problem(code)
