"""The weather of now in our six cities, from Open-Meteo. It is free and needs no key.

Only the fixed middle of the city is sent, and nothing about the person. No weather is never an
error: without it, the page just has no offer.
"""

import logging
from time import time

import httpx2
from pydantic import BaseModel, Field, ValidationError

from app.config import pretend_weather
from app.policy.location import CITY_POINTS
from app.policy.weather_offer import Weather

logger = logging.getLogger("twiggy.weather")

URL = "https://api.open-meteo.com/v1/forecast"
FIELDS = "temperature_2m,precipitation,weather_code"
TIMEOUT = httpx2.Timeout(3, connect=2)  # seconds
TRANSPORT: httpx2.BaseTransport | None = None  # tests put a fake here

KEEP = 30 * 60  # seconds, for each city
REST = 5 * 60  # after a failure, so that not every page waits for a service that is away

# city: (until when it counts, the weather or None after a failure). Each server has its own.
kept: dict[str, tuple[float, Weather | None]] = {}
seconds_now = time  # tests put their own clock here

# For PRETEND_WEATHER in .env, only on a local computer
PRETEND = {"rain": Weather(24, 1.2, 61), "hot": Weather(36, 0, 0), "cold": Weather(14, 0, 0)}


class Current(BaseModel, strict=True):
    """Anything outside these limits is a mistake, and then we have no weather."""

    temperature_2m: float = Field(ge=-20, le=55, allow_inf_nan=False)
    precipitation: float = Field(ge=0, le=500, allow_inf_nan=False)
    weather_code: int = Field(ge=0, le=99)


class Answer(BaseModel):
    current: Current


def weather_in(city: str) -> Weather | None:
    """None: we don't know it."""
    if pretended := PRETEND.get(pretend_weather() or ""):
        return pretended
    until, weather = kept.get(city, (0, None))
    if seconds_now() >= until:
        weather = ask_open_meteo(city)
        kept[city] = seconds_now() + (KEEP if weather else REST), weather
    return weather


def ask_open_meteo(city: str) -> Weather | None:
    lat, lng = CITY_POINTS[city]
    try:
        with httpx2.Client(timeout=TIMEOUT, transport=TRANSPORT) as client:
            answer = client.get(URL, params={"latitude": lat, "longitude": lng, "current": FIELDS})
        if answer.status_code == 200:
            now = Answer.model_validate_json(answer.content).current
            return Weather(now.temperature_2m, now.precipitation, now.weather_code)
        reason = str(answer.status_code)
    except (httpx2.HTTPError, ValidationError) as error:
        reason = type(error).__name__
    logger.warning("No weather for %s: %s", city, reason)
    return None
