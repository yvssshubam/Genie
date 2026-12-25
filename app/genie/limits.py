"""The daily stop for AI calls, so that a mistake in a script can't use up the free quota, and the
short rest of an AI that is busy.

Every AI model is wrapped in CountedModel. There is no other way to an AI in this app.
"""

import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta

from anyio import to_thread
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError, ModelRequestTimeout
from pydantic_ai.models import Model
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.usage import UsageLimits

from app.config import AiChoice, ai_tool_calls
from app.genie.ai_state import day_key, is_resting, pause_key, silence_key, stop_at
from app.services.errors import TooManyTries
from app.services.rate_limits import (
    count_try,
    raise_count,
    reset_count,
    start_window,
)

logger = logging.getLogger("twiggy.genie")

SILENCE_WINDOW = timedelta(hours=1)  # two silent calls in this time, with no answer between them


class QuotaUsedUp(ModelAPIError):
    """We refused the call ourselves. FallbackModel moves to the next model on this error."""


class AiIsResting(ModelAPIError):
    """It was busy less than a minute ago, so we don't ask it. The next model gets the call."""


def count_ai_call(choice: AiChoice) -> None:
    """The one gate in front of every AI call. It counts first, then lets the call go or not."""
    if is_resting(choice):
        raise AiIsResting(choice.model, "it was busy a moment ago")
    try:
        count_try(day_key(choice), stop_at(choice), timedelta(days=2))
    except TooManyTries:
        raise QuotaUsedUp(choice.model, "our daily stop is reached") from None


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


def note_silence(model: str) -> None:
    """The second time in a row, that AI rests for a minute, like a busy one. Otherwise everybody
    would wait 10 seconds for it again."""
    try:
        count_try(silence_key(model), 1, SILENCE_WINDOW)
    except TooManyTries:
        start_window(pause_key(model))
        reset_count(silence_key(model))


async def goes_to_the_next(error: Exception) -> bool:
    """For FallbackModel: the next AI gets the call after every error of this one. An AI that said
    nothing for 10 seconds is only seen here: CountedModel is just cancelled then."""
    if isinstance(error, ModelRequestTimeout):
        log_failed_call(error.model_name, error)
        await to_thread.run_sync(note_silence, error.model_name)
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
            await to_thread.run_sync(reset_count, silence_key(self.choice.model))
        except ModelAPIError as error:
            log_failed_call(self.choice.model, error)
            if not isinstance(error, ModelHTTPError):
                raise
            if is_daily_limit(error):  # don't ask this one again today
                await to_thread.run_sync(raise_count, day_key(self.choice), stop_at(self.choice))
            elif is_busy(error):
                await to_thread.run_sync(start_window, pause_key(self.choice.model))
            raise
