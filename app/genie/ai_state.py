"""Can an AI answer now? How often each one was asked today, and which one rests.

This file loads no AI library. They take more than a second, and the first page of the menu waits
for this answer. limits.py does the counting.
"""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

from app.config import AiChoice, ai_key, ai_order, ai_stop_percent
from app.services.rate_limits import hash_key, is_in_window, read_count

# Google's day starts at midnight in California: 1:30 PM in India in winter. In summer it is one
# hour earlier there, which only makes our new day start an hour late.
CALIFORNIA = timezone(timedelta(hours=-8))

# How long an AI rests after it was busy. It is saved in the database, for all copies of the app.
PAUSE = timedelta(minutes=1)

# "busy": at least one AI is only resting. "used_up": all have reached their daily stop.
AiState = Literal["ready", "busy", "used_up", "no_key"]


def quota_day(now: datetime) -> str:
    return now.astimezone(CALIFORNIA).date().isoformat()


def day_key(choice: AiChoice) -> str:
    return hash_key("ai", choice.model, quota_day(datetime.now(UTC)))


def pause_key(model: str) -> str:
    return hash_key("ai-pause", model)


def silence_key(model: str) -> str:
    return hash_key("ai-silent", model)


def stop_at(choice: AiChoice) -> int:
    return choice.daily_limit * ai_stop_percent() // 100


def usable_choices() -> list[AiChoice]:
    """The models that have a key."""
    return [choice for choice in ai_order() if ai_key(choice.provider)]


def calls_today(choice: AiChoice) -> int:
    return read_count(day_key(choice))


def is_resting(choice: AiChoice) -> bool:
    return is_in_window(pause_key(choice.model), PAUSE)


def ai_state(choices: Iterable[AiChoice]) -> AiState:
    """Can any of these models answer now? `choices` are the ones that have a key."""
    state = "no_key"
    for choice in choices:
        if calls_today(choice) >= stop_at(choice):
            state = "busy" if state == "busy" else "used_up"
        elif is_resting(choice):
            state = "busy"
        else:
            return "ready"
    return state


def state_now() -> AiState:
    return ai_state(usable_choices())
