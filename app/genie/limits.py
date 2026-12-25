"""The daily stop for AI calls, so that a mistake in a script can't use up the free quota, and the
short rest of an AI that is busy.

Every AI model is wrapped in CountedModel. There is no other way to an AI in this app.
"""

import logging
from collections.abc import AsyncGenerator, Callable, Iterable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

from anyio import to_thread
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError, ModelRequestTimeout
from pydantic_ai.models import Model
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.usage import UsageLimits

from app.config import AiChoice, ai_stop_percent, ai_tool_calls
from app.services.errors import TooManyTries
from app.services.rate_limits import (
    count_try,
    hash_key,
    is_in_window,
    raise_count,
    read_count,
    start_window,
)

logger = logging.getLogger("twiggy.genie")

# Google's day starts at midnight in California: 1:30 PM in India in winter. In summer it is one
# hour earlier there, which only makes our new day start an hour late.
CALIFORNIA = timezone(timedelta(hours=-8))

# How long an AI rests after it was busy. It is saved in the database, for all copies of the app.
PAUSE = timedelta(minutes=1)

# "busy": at least one AI is only resting. "used_up": all have reached their daily stop.
AiState = Literal["ready", "busy", "used_up", "no_key"]


class QuotaUsedUp(ModelAPIError):
    """We refused the call ourselves. FallbackModel moves to the next model on this error."""


class AiIsResting(ModelAPIError):
    """It was busy less than a minute ago, so we don't ask it. The next model gets the call."""


def quota_day(now: datetime) -> str:
    return now.astimezone(CALIFORNIA).date().isoformat()


def day_key(choice: AiChoice) -> str:
    return hash_key("ai", choice.model, quota_day(datetime.now(UTC)))


def pause_key(choice: AiChoice) -> str:
    return hash_key("ai-pause", choice.model)


def stop_at(choice: AiChoice) -> int:
    return choice.daily_limit * ai_stop_percent() // 100


def count_ai_call(choice: AiChoice) -> None:
    """The one gate in front of every AI call. It counts first, then lets the call go or not."""
    if is_resting(choice):
        raise AiIsResting(choice.model, "it was busy a moment ago")
    try:
        count_try(day_key(choice), stop_at(choice), timedelta(days=2))
    except TooManyTries:
        raise QuotaUsedUp(choice.model, "our daily stop is reached") from None


def calls_today(choice: AiChoice) -> int:
    return read_count(day_key(choice))


def is_resting(choice: AiChoice) -> bool:
    return is_in_window(pause_key(choice), PAUSE)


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


def is_daily_limit(error: ModelHTTPError) -> bool:
    """Google writes "PerDay" and Groq writes "per day". A limit per minute is over soon."""
    text = str(error.body).lower().replace(" ", "")
    return error.status_code == 429 and "perday" in text


def is_busy(error: ModelHTTPError) -> bool:
    """429 is a limit per minute here. From 500 on, the AI's own server has too much to do."""
    return error.status_code == 429 or error.status_code >= 500


def log_failed_call(model: str, error: ModelAPIError) -> None:
    """Which AI failed, and the number of the error or else its kind. Never the text of the error:
    it can hold a part of the chat or of the key."""
    logger.warning(
        "AI call failed: %s, %s", model, getattr(error, "status_code", type(error).__name__)
    )


def goes_to_the_next(error: Exception) -> bool:
    """For FallbackModel: the next AI gets the call after every error of this one. An AI that said
    nothing for 10 seconds is only seen here: CountedModel is just cancelled then."""
    if isinstance(error, ModelRequestTimeout):
        log_failed_call(error.model_name, error)
    return isinstance(error, ModelAPIError)


def run_limits() -> UsageLimits:
    """For one message: a last request may follow the last tool call, to write the answer."""
    tool_calls = ai_tool_calls()
    return UsageLimits(tool_calls_limit=tool_calls, request_limit=tool_calls + 1)


class CountedModel(WrapperModel):
    """Counts each request before it is sent, also one that fails."""

    def __init__(
        self,
        wrapped: Model,
        choice: AiChoice,
        on_answer: Callable[[str], None] | None = None,
        skip: Callable[[], bool] | None = None,
        on_send: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(wrapped)
        self.choice = choice
        self.on_answer = on_answer or (lambda model: None)
        self.skip = skip or (lambda: False)
        self.on_send = on_send or (lambda: None)

    async def request(self, *args, **options):
        async with self.counted():
            response = await super().request(*args, **options)
            self.on_answer(self.choice.model)
            return response

    @asynccontextmanager
    async def request_stream(self, *args, **options):
        async with self.counted(), super().request_stream(*args, **options) as stream:
            self.on_answer(self.choice.model)
            yield stream

    @asynccontextmanager
    async def counted(self) -> AsyncGenerator[None]:
        if self.skip():
            raise QuotaUsedUp(self.choice.model, "this call is not needed")
        await to_thread.run_sync(count_ai_call, self.choice)
        self.on_send()
        try:
            yield
        except ModelAPIError as error:
            log_failed_call(self.choice.model, error)
            if not isinstance(error, ModelHTTPError):
                raise
            if is_daily_limit(error):  # don't ask this one again today
                await to_thread.run_sync(raise_count, day_key(self.choice), stop_at(self.choice))
            elif is_busy(error):
                await to_thread.run_sync(start_window, pause_key(self.choice))
            raise
