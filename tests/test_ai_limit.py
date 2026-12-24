"""The daily stop for AI calls. A fake AI is used here, so these tests cost no quota."""

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import FallbackExceptionGroup, ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import FunctionModel

from app import config
from app.genie.limits import CountedModel, all_used_up, calls_today, quota_day, run_limits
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
    assert all_used_up([choice])
    with pytest.raises(FallbackExceptionGroup):
        ask(model)
    assert len(sent) == 9  # the tenth never left our server


def test_no_call_is_sent_when_the_message_is_already_answered(seeded):
    choice = new_choice()
    model = CountedModel(FunctionModel(say_hello), choice, is_done=lambda: True)
    with pytest.raises(FallbackExceptionGroup):
        ask(FallbackModel(model))
    assert calls_today(choice) == 0


def test_the_next_ai_takes_over(seeded):
    first, second = new_choice(), new_choice()

    def limit_reached(messages, info):
        raise ModelHTTPError(429, "fake", {"error": "too many requests per minute"})

    model = FallbackModel(fake_ai(first, limit_reached), fake_ai(second, say_hello))
    assert ask(model).output == "hello"
    assert not all_used_up([first])  # only a busy minute: it is tried again next time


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
    assert all_used_up([choice])
    assert len(sent) == 1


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
        ("google", "gemini-3.1-flash-lite", 500),
        ("groq", "openai/gpt-oss-120b", 100),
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
