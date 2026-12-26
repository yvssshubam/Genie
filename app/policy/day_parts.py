"""The parts of the day in India, and what people usually eat then.

Every city we deliver to has the same time. The dishes have no labels such as "breakfast", so a
part of the day has the cuisines that fit it.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))  # no summer time

MAIN_COURSE = ("North Indian", "Chinese", "Biryani", "Seafood", "Healthy")


@dataclass(frozen=True)
class PartOfDay:
    starts: time
    words: str  # how the line under "You might like" starts
    cuisines: tuple[str, ...]


PARTS = [
    PartOfDay(time(5, 0), "For breakfast", ("South Indian",)),
    PartOfDay(time(11, 30), "For lunch", MAIN_COURSE),
    PartOfDay(time(16, 0), "For this evening", ("Street Food",)),
    PartOfDay(time(19, 0), "For dinner", MAIN_COURSE),
    PartOfDay(time(21, 30), "For tonight", ("Desserts",)),
]


def moment_in(words: str, now: datetime) -> datetime:
    """A moment of today in the part that starts with these words, such as "For dinner"."""
    [starts] = [part.starts for part in PARTS if part.words == words]
    return datetime.combine(now.astimezone(INDIA).date(), starts, INDIA)


def part_of_day(moment: datetime) -> PartOfDay:
    clock = moment.astimezone(INDIA).time()
    started = [part for part in PARTS if part.starts <= clock]
    return started[-1] if started else PARTS[-1]  # before 5 AM it is still the night
