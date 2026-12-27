"""When the weather is a reason to ask "Something spicy?" on the first menu page.

All the rules are here. The weather only makes an offer: it never says that a dish suits it, and
it changes no ranking and no search. A tap searches for `wish`, as if the person had typed it.
"""

from typing import Literal, NamedTuple

from pydantic import BaseModel

COLD_UNTIL, HOT_FROM = 20, 33  # degrees Celsius, both included

# The WMO weather codes with water from the sky: drizzle, rain, showers and thunderstorms. No snow.
RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 97, 99}

SPICY, MILD = "Something spicy", "Something mild"  # both are in app/genie/shortcuts.py


class Weather(NamedTuple):
    degrees: float
    precipitation: float  # millimetres in the last 15 minutes
    code: int


class WeatherOffer(BaseModel):
    """The page writes the sentence: see talkLines.js."""

    reason: Literal["rain", "cold", "hot"]
    city: str
    degrees: int
    wish: str


def choose_offer(city: str, weather: Weather) -> WeatherOffer | None:
    # Both must agree, because the page says "It's raining".
    if weather.code in RAIN_CODES and weather.precipitation > 0:
        reason, wish = "rain", SPICY
    elif weather.degrees <= COLD_UNTIL:
        reason, wish = "cold", SPICY
    elif weather.degrees >= HOT_FROM:
        reason, wish = "hot", MILD
    else:
        return None
    return WeatherOffer(reason=reason, city=city, degrees=round(weather.degrees), wish=wish)
