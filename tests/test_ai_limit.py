"""The daily stop for AI calls. A fake AI is used here, so these tests cost no quota."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    FallbackExceptionGroup,
    ModelAPIError,
    ModelHTTPError,
    UsageLimitExceeded,
)
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import update

from app import config
from app.db.models import RateLimit
from app.db.session import transaction
from app.genie.agent import make_model
from app.genie.ai_state import ai_state, calls_today, pause_key, quota_day
from app.genie.limits import CountedModel, goes_to_the_next, run_limits
from app.services.rate_limits import read_count


def new_choice(daily_limit=10) -> config.AiChoice:
    """A model name that no other test has used, so its count starts at zero."""
    return config.AiChoice("google", f"fake-{uuid.uuid4().hex}", daily_limit)


def fake_ai(choice, answer) -> CountedModel:
    return CountedModel(FunctionModel(answer), choice)


def say_hello(messages, info):
    return ModelResponse(parts=[TextPart("hello")])


def ask(model, **options):
    return asyncio.run(Agent(model, retries=0).run("hi", **options))


def test_every_call_is_counted_before_it_is_sent(seeded):
    choice = new_choice()
    seen = []

    def answer(messages, info):
        seen.append(calls_today(choice))
        return say_hello(messages, info)

    ask(fake_ai(choice, answer))
    ask(fake_ai(choice, answer))
    assert seen == [1, 2]


def test_a_failed_call_is_counted_too(seeded):
    choice = new_choice()

    def fail(messages, info):
        raise ModelHTTPError(500, "fake")

    with pytest.raises(ModelHTTPError):
        ask(fake_ai(choice, fail))
    assert calls_today(choice) == 1


def test_it_stops_at_90_percent(seeded):
    choice = new_choice(daily_limit=10)
    sent = []

    def answer(messages, info):
        sent.append(1)
        return say_hello(messages, info)

    model = FallbackModel(fake_ai(choice, answer))
    for _ in range(9):
        ask(model)
    assert ai_state([choice]) == "used_up"
    with pytest.raises(FallbackExceptionGroup):
        ask(model)
    assert len(sent) == 9  # the tenth never left our server


def test_no_call_is_sent_when_the_message_is_already_answered(seeded):
    choice = new_choice()
    model = CountedModel(FunctionModel(say_hello), choice, skip=lambda: True)
    with pytest.raises(FallbackExceptionGroup):
        ask(FallbackModel(model))
    assert calls_today(choice) == 0


def test_the_next_ai_takes_over(seeded):
    first, second = new_choice(), new_choice()

    def limit_reached(messages, info):
        raise ModelHTTPError(429, "fake", {"error": "too many requests per minute"})

    model = FallbackModel(fake_ai(first, limit_reached), fake_ai(second, say_hello))
    assert ask(model).output == "hello"
    assert ai_state([first]) == "busy"  # only for a minute, not until tomorrow


@pytest.mark.parametrize(
    "body",
    [
        {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"},
        {"error": {"message": "Rate limit reached on requests per day (RPD): Limit 100"}},
    ],
)
def test_a_daily_limit_stops_that_ai_until_the_next_day(seeded, body):
    choice = new_choice()
    sent = []

    def limit_reached(messages, info):
        sent.append(1)
        raise ModelHTTPError(429, "fake", body)

    model = FallbackModel(fake_ai(choice, limit_reached), fake_ai(new_choice(), say_hello))
    ask(model)
    ask(model)
    assert ai_state([choice]) == "used_up"
    assert len(sent) == 1


def a_minute_later(choice) -> None:
    with transaction() as db:
        db.execute(
            update(RateLimit)
            .where(RateLimit.key == pause_key(choice.model))
            .values(window_start=RateLimit.window_start - timedelta(seconds=61))
        )


@pytest.mark.parametrize("status", [429, 500, 503, 529])
def test_a_busy_ai_rests_for_a_minute(seeded, status):
    choice = new_choice()
    sent = []

    def busy(messages, info):
        sent.append(1)
        raise ModelHTTPError(status, "fake", "too many requests per minute")

    model = FallbackModel(fake_ai(choice, busy), fake_ai(new_choice(), say_hello))
    ask(model)
    ask(model)
    assert (len(sent), calls_today(choice)) == (1, 1)  # not asked, and not counted
    a_minute_later(choice)
    assert ai_state([choice]) == "ready"
    ask(model)
    assert len(sent) == 2
    assert ai_state([choice]) == "busy"  # it failed again, so a new minute starts


def silent_then(choice, *script) -> FallbackModel:
    """`script`: how long each answer of the first AI takes to start. The second one works."""
    waits = list(script)

    async def answer(messages, info):
        await asyncio.sleep(waits.pop(0))
        yield "hello"

    async def works(messages, info):
        yield "hello"

    # The error has the name of the model inside: see the next test.
    inside = FunctionModel(stream_function=answer, model_name=choice.model)
    first = CountedModel(inside, choice)
    second = CountedModel(FunctionModel(stream_function=works), new_choice())
    return FallbackModel(first, second, fallback_on=goes_to_the_next)


def ask_streamed(model) -> None:
    async def read():
        settings = {"first_event_timeout": 0.2}
        async with Agent(model, retries=0).run_stream("hi", model_settings=settings) as run:
            assert await run.get_output() == "hello"

    asyncio.run(read())


def test_an_ai_that_is_silent_twice_in_a_row_rests_for_a_minute(seeded):
    choice = new_choice()
    model = silent_then(choice, 5, 5, 0)
    ask_streamed(model)
    assert ai_state([choice]) == "ready"  # once can be bad luck
    ask_streamed(model)
    assert ai_state([choice]) == "busy"
    ask_streamed(model)
    assert calls_today(choice) == 2  # it was not asked, so nobody waited for it
    a_minute_later(choice)
    ask_streamed(model)
    assert calls_today(choice) == 3 and ai_state([choice]) == "ready"


@pytest.mark.parametrize("provider", ["google", "groq"])
def test_a_real_model_has_the_name_from_our_settings(monkeypatch, provider):
    """The rest of a silent AI is saved under the name in the error. Nothing is sent here."""
    monkeypatch.setenv(config.AI_KEYS[provider], "not a real key")
    [choice] = [one for one in config.ai_order() if one.provider == provider][:1]
    assert make_model(choice).model_name == choice.model


def test_an_answer_between_two_silent_calls_starts_the_count_again(seeded):
    choice = new_choice()
    model = silent_then(choice, 5, 0, 5)
    for _ in range(3):
        ask_streamed(model)
    assert calls_today(choice) == 3 and ai_state([choice]) == "ready"


def test_another_error_is_no_reason_to_rest(seeded):
    choice = new_choice()

    def wrong(messages, info):
        raise ModelHTTPError(400, "fake", "bad request")

    ask(FallbackModel(fake_ai(choice, wrong), fake_ai(new_choice(), say_hello)))
    assert ai_state([choice]) == "ready"


def test_the_state_of_all_ais_together(seeded):
    def busy(messages, info):
        raise ModelHTTPError(503, "fake", "overloaded")

    ready, resting, used_up = new_choice(), new_choice(), new_choice(daily_limit=0)
    ask(FallbackModel(fake_ai(resting, busy), fake_ai(ready, say_hello)))
    assert ai_state([]) == "no_key"
    assert ai_state([used_up]) == "used_up"
    assert ai_state([used_up, resting]) == "busy"  # one of them is back in a minute
    assert ai_state([used_up, resting, ready]) == "ready"


def test_an_ai_that_never_stops_asking_for_tools(seeded):
    choice = new_choice(daily_limit=1000)

    def always_a_tool(messages, info):
        return ModelResponse(parts=[ToolCallPart("look", {})])

    agent = Agent(fake_ai(choice, always_a_tool))
    looked = []

    @agent.tool_plain
    def look() -> str:
        looked.append(1)
        return "nothing"

    with pytest.raises(UsageLimitExceeded):
        asyncio.run(agent.run("hi", usage_limits=run_limits()))
    assert len(looked) == 8
    assert calls_today(choice) <= 9


def test_the_day_starts_when_google_starts_it():
    """Midnight in California is 1:30 PM in India."""
    assert quota_day(datetime(2026, 12, 25, 7, 59, tzinfo=UTC)) == "2026-12-24"
    assert quota_day(datetime(2026, 12, 25, 8, 0, tzinfo=UTC)) == "2026-12-25"


def test_a_key_that_was_never_used_counts_zero(seeded):
    assert read_count(uuid.uuid4().hex) == 0


# Settings


def test_the_order_is_one_setting(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER_ORDER", raising=False)
    assert config.ai_order() == [
        ("google", "gemini-3.5-flash-lite", 500),
        ("groq", "openai/gpt-oss-120b", 100),
        ("google", "gemini-3.1-flash-lite", 500),
    ]
    monkeypatch.setenv("AI_PROVIDER_ORDER", "groq:openai/gpt-oss-120b=50, google:one=20")
    assert config.ai_order() == [("groq", "openai/gpt-oss-120b", 50), ("google", "one", 20)]


@pytest.mark.parametrize("wrong", ["gemini", "google:x", "google:x=many", "openai:x=5", ""])
def test_a_wrong_order_is_refused(monkeypatch, wrong):
    monkeypatch.setenv("AI_PROVIDER_ORDER", wrong)
    if wrong == "":
        assert len(config.ai_order()) == 3  # empty means: not set
    else:
        with pytest.raises(RuntimeError, match="AI_PROVIDER_ORDER"):
            config.ai_order()


# The log


@pytest.mark.parametrize("status", [400, 429, 503])
def test_a_failed_call_is_logged_without_its_text(seeded, caplog, status):
    choice = new_choice()

    def fail(messages, info):
        raise ModelHTTPError(status, "fake", {"error": "no peanuts, key AIza-secret"})

    ask(FallbackModel(fake_ai(choice, fail), fake_ai(new_choice(), say_hello)))
    lines = [one for one in caplog.records if one.name == "twiggy.genie"]
    assert [one.getMessage() for one in lines] == [f"AI call failed: {choice.model}, {status}"]
    assert lines[0].levelname == "WARNING"
    assert "peanuts" not in caplog.text and "AIza" not in caplog.text


def test_an_error_without_a_number_is_logged_by_its_kind(seeded, caplog):
    choice = new_choice()

    def fail(messages, info):
        raise ModelAPIError("fake", "no peanuts")

    ask(FallbackModel(fake_ai(choice, fail), fake_ai(new_choice(), say_hello)))
    assert f"AI call failed: {choice.model}, ModelAPIError" in caplog.text
    assert "peanuts" not in caplog.text


def test_a_call_that_we_did_not_send_is_no_failure(seeded, caplog):
    ask(
        FallbackModel(
            fake_ai(new_choice(daily_limit=0), say_hello), fake_ai(new_choice(), say_hello)
        )
    )
    assert "AI call failed" not in caplog.text
