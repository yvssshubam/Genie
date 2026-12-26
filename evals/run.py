"""Sends the sample requests to Genie, as a scripted customer, and saves what happened.

    uv run python -m evals.run --name try-1 --model fake
    uv run python -m evals.run --name trial --model gemini-3.1-flash-lite --ids 1,3,8 --max-calls 12

It runs only on this computer, with the database twiggy_test and a new test user for each request.
Give the same name again to go on with a run that stopped. It judges nothing: evals/grade.py does.
"""

import argparse
import logging
import os
import time
from collections.abc import Callable

from fastapi.testclient import TestClient

from app.api.visitor import COOKIE_NAME
from app.config import DEFAULT_AI_ORDER, ai_key, ai_order
from app.db.models import User
from app.db.session import transaction
from app.genie import agent
from app.main import app
from app.policy.location import placeholder_address
from app.services.profiles import city_centre, set_up_profile
from app.services.sessions import start_session
from evals.fake_ai import fake_model
from evals.local import calls_left, code_version, use_test_database, used_today
from evals.meter import MeasuredModel, Meter
from evals.requests import Request, all_requests, choose
from evals.store import now, open_run, save_run

SITE = "http://localhost:8000"
FAKE = "fake"
SMALL_LIMIT = 12  # AI calls, when no other number is typed
MOST_MESSAGES = 7  # from one customer
MOST_ERRORS = 3  # in a row, then the run stops
ROUNDS = 3  # a request that broke off is tried again at the end, at most twice
REST = 61  # seconds. After an error 429 or 503 the app itself lets that AI rest for a minute
PLACES = ("first", "second", "third")


# One customer


def new_customer(profile: dict) -> tuple[str, dict]:
    """A new user with this profile, logged in. Like "Try the demo": no email and no password."""
    city = profile["city"]
    with transaction() as db:
        user = User(email=None, password_hash=None)
        db.add(user)
        db.flush()
        set_up_profile(
            db,
            user.id,
            diet=profile["diet"],
            city=city,
            no_allergies=not profile["allergens"],
            allergies=profile["allergens"],
            budget=profile.get("budget"),
            address_text=placeholder_address(city),
            point=city_centre(city),
        )
        token = start_session(db, user.id)
    return str(user.id), {"Origin": SITE, "Cookie": f"{COOKIE_NAME}={token}"}


def next_message(request: Request, turns: list[dict]) -> tuple[str, str] | None:
    """What the customer does now: (words, "typed" or "tapped"). None: the talk is over.

    It is a fixed script, so that every run is the same. When Genie asks what they like, the
    customer taps the first button. They choose the first dish, and say yes to an order.
    """
    if not turns:
        return request.text, "typed"
    last = turns[-1]
    if request.kind != "order" or last["role"] == "order":
        return None
    if last["preview_id"]:
        # Above ₹2,000 there is a second question, and it needs a second yes.
        return ("yes", "typed") if last["asks_again"] or last["sent"] != "yes" else None
    if last["offered"]:
        prices = [dish["price"] for dish in last["offered"]]
        place = next((i for i, price in enumerate(prices) if price > request.pick_above), None)
        answer = None if place is None else (f"the {PLACES[place]} one", "typed")
    else:
        answer = (last["choices"][0], "tapped") if last["choices"] else None
    if answer and answer[0] in [turn["sent"] for turn in turns]:
        return None  # it did not help the first time
    return answer


def talk(
    server: TestClient,
    request: Request,
    meter: Meter,
    new_customer: Callable = new_customer,
    next_message: Callable = next_message,
) -> dict:
    """The whole chat of one customer, with what each message cost."""
    user_id, headers = new_customer(request.profile)
    chat_id = server.get("/api/chat", headers=headers).json()["conversation_id"]
    turns = []
    while len(turns) < MOST_MESSAGES and (words := next_message(request, turns)):
        meter.wait_for_room()
        before = len(meter.calls)
        start = time.perf_counter()
        body = {"conversation_id": chat_id, "text": words[0], "how": words[1]}
        response = server.post("/api/chat", json=body, headers=headers)
        seconds = time.perf_counter() - start
        response.raise_for_status()
        page = server.get("/api/chat", headers=headers).json()
        calls, last = meter.calls[before:], page["messages"][-1]
        turns.append(
            {
                "sent": words[0],
                "how": words[1],
                "seconds": round(seconds, 2),
                "ai_calls": len(calls),
                "input_tokens": sum(call.input_tokens for call in calls),
                "output_tokens": sum(call.output_tokens for call in calls),
                "ai_sent": [tool for call in calls for tool in call.tools],
                "ai_errors": [call.error for call in calls if call.error],
                "role": last["role"],
                "text": last["text"],
                "steps": last["steps"],
                "preview_id": last["preview_id"],
                "asks_again": last["asks_again"],
                "offered": page["offered"],
                "choices": page["choices"],
            }
        )
        if turns[-1]["ai_errors"] or meter.limit_reached:
            break
    return {
        "user_id": user_id,
        "conversation_id": chat_id,
        "finished": now(),
        "turns": turns,
    }


# The run


def why_it_broke_off(result: dict, meter: Meter) -> str | None:
    """The AI's server or our own limit, and not something that Genie did."""
    if meter.limit_reached:
        return "the limit of this run"
    errors = result["turns"][-1]["ai_errors"]
    return f"AI error {', '.join(errors)}" if errors else None


def run_requests(server: TestClient, run: dict, requests: list[Request], meter: Meter) -> str:
    """Returns why it ended. A request that broke off is not saved as a result, only noted."""
    errors, code = 0, code_version()
    for request in requests * ROUNDS:
        if request.id in run["results"]:
            continue
        result = talk(server, request, meter)
        why = why_it_broke_off(result, meter)
        if why is None:
            errors = 0
            run["results"][request.id] = result | {"code": code}
            save_run(run)
            calls = sum(turn["ai_calls"] for turn in result["turns"])
            print(f"{request.id:>3}  {calls} AI calls  {request.text}")
            continue
        run["stopped"].append(
            {"id": request.id, "why": why, "when": now(), "turns": result["turns"]}
        )
        save_run(run)
        print(f"{request.id:>3}  broke off: {why}")
        if meter.limit_reached:
            return "The limit of this run is reached. The same command goes on, when you allow it."
        errors += 1
        if errors == MOST_ERRORS:
            return f"Stopped after {MOST_ERRORS} errors in a row. The same command goes on."
        meter.sleep(REST)
    missing = [request.id for request in requests if request.id not in run["results"]]
    return f"Still missing: {', '.join(missing)}." if missing else "All of them ran."


def use_only(model: str, meter: Meter) -> None:
    """One model, and no other one after it: a run never mixes models."""
    make_real_model = agent.make_model
    if model == FAKE:
        os.environ["AI_PROVIDER_ORDER"] = f"google:{FAKE}=1000000"
        os.environ["GEMINI_API_KEY"] = "no key is needed"
    else:
        known = {part.partition(":")[2].rpartition("=")[0]: part for part in all_models()}
        if model not in known:
            raise SystemExit(f"Choose one of: {FAKE}, {', '.join(known)}")
        os.environ["AI_PROVIDER_ORDER"] = known[model]
        if not ai_key(ai_order()[0].provider):
            raise SystemExit("There is no key for this model in .env.")
    agent.make_model = lambda choice: MeasuredModel(
        fake_model() if model == FAKE else make_real_model(choice), meter
    )


def all_models() -> list[str]:
    return DEFAULT_AI_ORDER.split(",")


def main() -> None:
    parser = argparse.ArgumentParser(description="Runs the sample requests through Genie.")
    parser.add_argument("--name", required=True, help="of this run. The same name goes on with it")
    parser.add_argument("--model", required=True, help=f"{FAKE}, or a real one")
    parser.add_argument("--ids", help="such as 1,3,A1. Without it: all")
    parser.add_argument("--max-calls", type=int, default=SMALL_LIMIT, help="AI calls in this run")
    options = parser.parse_args()

    use_test_database()
    logging.disable(logging.INFO)
    meter = Meter(options.max_calls)
    use_only(options.model, meter)
    if options.model == FAKE:
        meter.most_calls = 10_000
        meter.sleep = lambda seconds: None
        meter.wait_for_room = lambda: None
    else:
        choice = ai_order()[0]
        left = calls_left(choice)
        meter.most_calls = min(options.max_calls, left)
        print(f"{choice.model}: {used_today(choice)} calls used today on this laptop, {left} left")
        print(f"for tests. This run stops after {meter.most_calls}.")
    run = open_run(options.name, "genie", options.model)
    with TestClient(app, base_url=SITE) as server:
        ended = run_requests(server, run, choose(options.ids, all_requests()), meter)
    print(f"{ended} AI calls in this run: {len(meter.calls)}.")


if __name__ == "__main__":
    main()
