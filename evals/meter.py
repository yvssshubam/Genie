"""Measures every AI call of a run, and holds the hard limit of calls.

The app's own daily stop still counts each call too: this sits inside it.
"""

import time
from asyncio import CancelledError
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.models import Model, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel

CALLS_PER_MINUTE = 15  # the free limit of Gemini Flash-Lite
MOST_FOR_ONE_MESSAGE = 9  # app/genie/limits.py allows eight tool calls and one answer


class RunLimitReached(ModelAPIError):
    """This run may make no more AI calls. The call was not sent."""


@dataclass
class Call:
    started: float
    input_tokens: int = 0
    output_tokens: int = 0  # with the hidden thinking
    tools: list[dict] = field(default_factory=list)  # what the AI sent, to find the cause of a fail
    error: str | None = None  # only its kind or number, never its text


@dataclass
class Meter:
    most_calls: int
    now: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    calls: list[Call] = field(default_factory=list)
    limit_reached: bool = False
    most_for_one_message: int = MOST_FOR_ONE_MESSAGE

    @property
    def left(self) -> int:
        return self.most_calls - len(self.calls)

    def wait_for_room(self) -> None:
        """Before each message. Waiting inside a call would look like an AI that says nothing."""
        while True:
            newest = [one.started for one in self.calls if one.started > self.now() - 60]
            room = CALLS_PER_MINUTE - self.most_for_one_message
            if len(newest) <= room:
                return
            self.sleep(newest[-room - 1] + 60.5 - self.now())


def has_answered(stream: StreamedResponse | None) -> bool:
    return stream is not None and bool(stream.get().parts)


class MeasuredModel(WrapperModel):
    """Genie's answers are always streamed, so only that way is open."""

    def __init__(self, wrapped: Model, meter: Meter) -> None:
        super().__init__(wrapped)
        self.meter = meter

    async def request(self, *args, **options):
        raise NotImplementedError("Genie streams every answer.")

    @asynccontextmanager
    async def request_stream(self, *args, **options):
        if self.meter.left <= 0:
            self.meter.limit_reached = True
            raise RunLimitReached(self.model_name, "the limit of this run is reached")
        call = Call(self.meter.now())
        self.meter.calls.append(call)
        stream = None
        try:
            async with super().request_stream(*args, **options) as stream:
                yield stream
        except BaseException as error:
            if isinstance(error, ModelAPIError):
                call.error = str(getattr(error, "status_code", type(error).__name__))
            elif isinstance(error, CancelledError) and not has_answered(stream):
                call.error = "no answer"  # the app waits 10 seconds, and then cancels the call
            raise
        finally:
            if stream is not None:
                call.input_tokens = stream.usage.input_tokens
                call.output_tokens = stream.usage.output_tokens
                call.tools = [
                    {"tool": one.tool_name, "inputs": one.args_as_dict()}
                    for one in stream.get().tool_calls
                ]
