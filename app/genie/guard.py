"""Before the AI reads a message: is it for Genie at all?

Our own code answers what is clearly not about food, so that costs no AI call. It never touches
the cart or an open order, and an allergy in the message is saved in any case. An emergency always
gets its answer. All of this is only for our own chat: /mcp has nothing of it.
"""

import math
from datetime import timedelta
from uuid import UUID

from app.config import LONGEST_MESSAGE, messages_per_day
from app.policy.emergency import EMERGENCY, is_emergency
from app.policy.scope import FOOD_ONLY, ONLY_FOOD, Scope, is_about_food, is_encoded
from app.services.errors import TooManyTries
from app.services.flags import is_slowed
from app.services.rate_limits import count_try, hash_key

TOO_LONG = "That message is too long for me. Please tell me again in a few sentences."
PLAIN_WORDS = "That looks like a code to me. Please write it in plain words."
FOOD_PART = "I can only help with the food part of that."


def answer_without_ai(text: str, scope: Scope) -> str | None:
    """What our code answers by itself. None: the message goes on."""
    if is_emergency(text):
        return EMERGENCY
    if len(text) > LONGEST_MESSAGE:
        return TOO_LONG
    if is_encoded(text):
        return PLAIN_WORDS
    if scope.category and not scope.food_part:
        return ONLY_FOOD
    return None


def beside_an_order(words: str) -> str:
    """ "Want me to find you something?" would be a second question next to "Shall I place it?"."""
    return FOOD_ONLY if words == ONLY_FOOD else words


def is_slowed_down(user_id: UUID, text: str) -> bool:
    """After several flagged messages, only what is about food goes to the AI for some minutes."""
    return not is_about_food(text) and is_slowed(user_id)


def for_the_page(text: str) -> str:
    """The person's message as it is saved. A very long one is cut, but only after it was read."""
    return text if len(text) <= LONGEST_MESSAGE else text[: LONGEST_MESSAGE - 1] + "…"


# The daily limit of one person


def day_limit_key(user_id: UUID) -> str:
    return hash_key("genie-day", str(user_id))


def count_message(user_id: UUID) -> str | None:
    """Counts a message that an AI is going to read. Returns what we say when it is one too many.
    A yes, a button, "make it two" or "cancel my order" needs no AI, so it never comes here."""
    limit = messages_per_day()
    try:
        count_try(day_limit_key(user_id), limit, timedelta(days=1))
    except TooManyTries as error:
        return (
            f"You have used today's {limit} messages. I'm back in {time_left(error.retry_after)}. "
            "You can still tap dishes, order and track."
        )
    return None


def time_left(seconds: int) -> str:
    minutes = math.ceil(seconds / 60)
    number, unit = (minutes, "minute") if minutes < 60 else (math.ceil(minutes / 60), "hour")
    return f"{number} {unit}" + ("" if number == 1 else "s")
