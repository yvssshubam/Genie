"""Text to speech with Gnani (Timbre v3). Only our server calls it, so its key stays here.

The words come from aloud.py, never from the website. The sound is not saved, only kept in memory
for a while. Each answer is sent at most once: when it fails, the page uses the browser's own voice.
"""

import logging
from collections import OrderedDict
from datetime import timedelta
from uuid import UUID

import httpx2

from app.config import gnani_answers_per_day, gnani_key, voice_answers_per_day
from app.policy.hindi_names import with_hindi_names
from app.policy.spoken_numbers import with_number_words
from app.services import listening
from app.services.aloud import Aloud
from app.services.errors import AppError, TooManyTries
from app.services.rate_limits import count_try, hash_key

logger = logging.getLogger("twiggy.voice")

URL = "https://api.vachana.ai/api/v1/tts/inference"
VOICE = "Sunaina"
# The dish names are in Hindi letters, so every answer is a mix of two languages.
LANGUAGES = {"english": "hi-en", "hinglish": "hi-en"}
SOUND = {"container": "mp3", "bitrate": "64k", "sample_rate": 24_000}
LONGEST = 2048  # letters, Gnani's own limit
TIMEOUT = httpx2.Timeout(8, connect=3)  # seconds. The page waits 6, and keeps a late sound
TRANSPORT: httpx2.BaseTransport | None = None  # tests put a fake here

ANSWERS_PER_MINUTE = 10  # of one person
DAY_KEY = hash_key("gnani-speaks-day")

MOST_KEPT = 30  # sounds, of about 100 KB each
kept: OrderedDict[tuple[str, str], bytes] = OrderedDict()


def problem(code: str) -> AppError:
    return AppError(503, code, "Genie's voice is not available right now.")


def for_gnani(text: str) -> str:
    """The dish names in Hindi letters and the numbers in English words, or it says them wrong."""
    return with_number_words(with_hindi_names(text))


def say(user_id: UUID, answer: Aloud) -> bytes:
    """The answer as an MP3 file."""
    text, language = for_gnani(answer.text), LANGUAGES[answer.language]
    if sound := kept.get((text, language)):
        return sound
    key = gnani_key()
    if not key:
        raise problem("SPEAKING_OFF")
    if len(text) > LONGEST:
        raise problem("SPEAKING_FAILED")
    count_try(hash_key("speaks", str(user_id)), ANSWERS_PER_MINUTE, timedelta(minutes=1))
    count_try(hash_key("speaks-day", str(user_id)), voice_answers_per_day(), timedelta(days=1))
    try:
        listening.wait_for_our_turn()  # one call a second, for listening and speaking together
    except AppError:
        raise problem("SPEAKING_BUSY") from None
    try:
        count_try(DAY_KEY, gnani_answers_per_day(), timedelta(days=1))
    except TooManyTries:
        logger.warning("The spoken answers of today are used up")
        raise problem("SPEAKING_OFF") from None
    sound = ask_gnani(key, text, language)
    kept[text, language] = sound
    if len(kept) > MOST_KEPT:
        kept.popitem(last=False)
    return sound


def ask_gnani(key: str, text: str, language: str) -> bytes:
    body = {
        "text": text,
        "voice": VOICE,
        "model": "timbre-v3.0",
        "language": language,
        "audio_config": SOUND,
    }
    try:
        with httpx2.Client(timeout=TIMEOUT, transport=TRANSPORT) as client:
            answer = client.post(URL, headers={"X-API-Key-ID": key}, json=body)
    except httpx2.HTTPError as error:
        reason, code = type(error).__name__, "SPEAKING_FAILED"
    else:
        is_sound = answer.headers.get("Content-Type", "").startswith("audio/")
        if answer.status_code == 200 and is_sound and answer.content:
            return answer.content
        reason = str(answer.status_code)
        # A wrong key or an empty account doesn't get better with the next try.
        codes = {429: "SPEAKING_BUSY"} | dict.fromkeys((401, 402, 403), "SPEAKING_OFF")
        code = codes.get(answer.status_code, "SPEAKING_FAILED")
    logger.warning("Gnani's voice failed: %s", reason)  # never its answer: it can hold the words
    raise problem(code)
