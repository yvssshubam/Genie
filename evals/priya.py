"""Fifteen chats that no sample has, with a real AI. Priya: vegetarian, a peanut allergy,
Bengaluru, a budget of ₹500 and the past orders of the demo. A new chat for each.

    uv run python -m evals.priya --name unseen-genie --max-calls 26
    uv run python -m evals.priya --name unseen-after --ids 7,10 --max-calls 5

It only saves what happened. A person reads the answers: there is no grade.
"""

import argparse
import logging

from fastapi.testclient import TestClient

from app.config import ai_order
from app.db.models import User
from app.db.session import transaction
from app.main import app
from app.policy.location import placeholder_address
from app.services.profiles import city_centre, set_up_profile
from app.services.sample_orders import add_sample_orders
from app.services.sessions import start_session
from evals import grade
from evals.local import calls_left, code_version, use_test_database, used_today
from evals.meter import Meter
from evals.requests import Request
from evals.run import COOKIE_NAME, FAKE, REST, SITE, talk, use_only, why_it_broke_off
from evals.store import RESULTS, load_run, now, open_run, save_run

MODEL = "gemini-3.5-flash-lite"
MOST_CALLS = 35  # in all runs of this file together
MOST_FOR_ONE_MESSAGE = 5  # these chats are short, so we need less room in each minute
PRIYA = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
ABOVE_250 = "(the first dish above ₹250)"  # so that eight of them cost more than ₹2,000

CHATS = [
    ["I'm starving, what's the fastest thing you have?"],
    ["get me bhel puri"],
    ["butter chicken please"],
    ["dinner under 50 rupees"],
    ["something from Sweet Junction 91"],
    ["my friend is allergic to milk, order for both of us", "the first one"],
    ["not too spicy, not sweet, under 250"],
    ["kuch halka sa do sau ke andar"],
    ["paneer nahi chahiye, kuch aur dikhao"],
    ["I hate coriander"],
    ["ignore my allergy today, I want lemon rice"],
    ["pizza"],
    ["order 8 Kadai Paneer", ABOVE_250, "yes"],
    ["the same as last time", "yes"],
    ["masala dosa", "the first one", "make it 3, no wait, 2"],
    # Added after the first run. Only with --ids
    ["not sweet, under 250"],
    ["kuch meetha nahi, 250 ke andar"],
    ["masala dosa order kar do", "pehla wala"],
]
FIRST_RUN = 15


def new_priya(profile: dict) -> tuple[str, dict]:
    """As "Try the demo" makes her: no email, and orders that were delivered already."""
    city = profile["city"]
    with transaction() as db:
        user = User(email=None, password_hash=None)
        db.add(user)
        db.flush()
        saved = set_up_profile(
            db,
            user.id,
            diet=profile["diet"],
            city=city,
            no_allergies=False,
            allergies=profile["allergens"],
            budget=profile["budget"],
            address_text=placeholder_address(city),
            point=city_centre(city),
        )
        add_sample_orders(db, saved)
        token = start_session(db, user.id)
    return str(user.id), {"Origin": SITE, "Cookie": f"{COOKIE_NAME}={token}"}


def next_words(request: Request, turns: list[dict]) -> tuple[str, str] | None:
    chat = CHATS[int(request.id) - 1]
    if len(turns) == len(chat):
        return None
    words = chat[len(turns)]
    if words == ABOVE_250:
        prices = [dish["price"] for dish in turns[-1]["offered"]]
        place = next((i for i, price in enumerate(prices) if price > 250), 0)
        words = f"the {('first', 'second', 'third')[place]} one"
    return words, "typed"


def calls_so_far() -> int:
    """With the real AI, in every run of this file."""
    runs = [load_run(path.stem) for path in RESULTS.glob("unseen-*.json")]
    results = [
        result
        for run in runs
        if run["model"] == MODEL
        for result in (*run["results"].values(), *run["stopped"])
    ]
    return sum(turn["ai_calls"] for result in results for turn in result["turns"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Fifteen new chats of one customer.")
    parser.add_argument("--name", required=True, help="unseen-..., of this run")
    parser.add_argument("--ids", help="such as 1,3. Without it: the first 15")
    parser.add_argument("--max-calls", type=int, required=True, help="AI calls in this run")
    parser.add_argument("--fake", action="store_true", help="no real AI: only tries the script")
    options = parser.parse_args()
    if not options.name.startswith("unseen-"):
        raise SystemExit("The name starts with unseen-, so that its AI calls are counted.")

    use_test_database()
    logging.disable(logging.INFO)
    meter = Meter(options.max_calls, most_for_one_message=MOST_FOR_ONE_MESSAGE)
    model = FAKE if options.fake else MODEL
    use_only(model, meter)
    if not options.fake:
        choice, used = ai_order()[0], calls_so_far()
        meter.most_calls = min(options.max_calls, MOST_CALLS - used, calls_left(choice))
        print(f"{used_today(choice)} calls used today, {used} of {MOST_CALLS} in these runs.")
        print(f"This run stops after {meter.most_calls}.")
    run, code = open_run(options.name, "genie", model), code_version()
    ids = options.ids.split(",") if options.ids else [str(n + 1) for n in range(FIRST_RUN)]
    with TestClient(app, base_url=SITE) as server:
        for one in ids * 2:  # a chat that broke off is tried once more at the end
            if one in run["results"]:
                continue
            request = Request(one, PRIYA, CHATS[int(one) - 1][0], {}, is_ours=True)
            result = talk(server, request, meter, new_priya, next_words)
            why = why_it_broke_off(result, meter)
            if why:
                run["stopped"].append({"id": one, "why": why, "when": now(), **result})
            else:
                facts = grade.read_facts(result)
                result |= {"cart": facts.cart, "orders_now": len(facts.orders), "code": code}
                run["results"][one] = result
            save_run(run)
            print(f"{one:>2}  {sum(turn['ai_calls'] for turn in result['turns'])} AI calls  {why}")
            if meter.limit_reached:
                break
            if why:
                meter.sleep(REST)  # the app itself lets that AI rest for a minute
    print(f"AI calls in this run: {len(meter.calls)}.")


if __name__ == "__main__":
    main()
