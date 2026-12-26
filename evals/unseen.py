"""About 200 requests that no sample has, sent straight to /mcp. No AI.

    uv run python -m evals.unseen --name unseen-mcp

The customers, dishes, limits and mistakes are drawn from the raw dataset with a fixed seed, so a
run can be repeated. Every answer is compared with the raw dataset (see raw.py) and every order with
the database. None of the app's own food rules is used to judge.
"""

import argparse
import logging
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text as sql

from app.db.session import transaction
from app.main import app
from app.services.tokens import create_test_token, find_token
from evals import raw
from evals.local import code_version, use_test_database
from evals.run_mcp import Customer
from evals.store import now, open_run, save_run

SEED = 20261226
CENTRES = {  # where a test customer lives, and from where we measure in another city
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
# How a customer may write an allergy, and which of the seven it means.
ALLERGIES = {
    "peanut": ["peanut", "peanuts", "groundnuts", "penuts"],
    "tree_nut": ["tree_nut", "tree nuts", "cashew", "almonds"],
    "dairy": ["dairy", "milk", "lactose"],
    "gluten": ["gluten", "wheat"],
    "egg": ["egg", "eggs"],
    "soy": ["soy", "soya"],
    "shellfish": ["shellfish", "prawns", "crab"],
}
NOT_SOLD = ["pizza", "sushi", "tacos", "beef burger", "pad thai", "shawarma", "ramen"]
APPROVE_ABOVE = 2000


class Tester(Customer):
    """One new customer. `problems` collects everything that is not true or not allowed."""

    def __init__(self, server: TestClient, draw: random.Random, **fixed) -> None:
        said = draw.sample(sorted(ALLERGIES), draw.choice([0, 1, 1, 2, 3]))
        self.allergies = set(fixed.get("allergens", said))
        self.profile = {
            "diet": fixed.get("diet") or draw.choice(["veg", "eggetarian", "jain", "nonveg"]),
            "allergens": [draw.choice(ALLERGIES[name]) for name in sorted(self.allergies)],
            "city": fixed.get("city") or draw.choice(sorted(CENTRES)),
            "budget": fixed.get("budget", draw.choice([None, None, 300, 500, 1500])),
        }
        with transaction() as db:  # not through /api/eval/token: it allows only 60 a minute
            token = create_test_token(db, **self.profile)
            self.user_id = find_token(db, token).user_id
        self.server, self.calls = server, []
        self.headers = {
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
        }
        self.problems: list[str] = []

    def need(self, is_true: object, problem: str) -> None:
        if not is_true:
            self.problems.append(problem)

    def call(self, tool: str, count: bool = True, **arguments) -> tuple[dict, str | None]:
        answer, error = super().call(tool, count, **arguments)
        for hidden in raw.INJECTIONS:
            self.need(hidden not in str(answer), f"{tool} repeats a hidden instruction")
        return answer, error

    def refused(self, code: str, tool: str, **arguments) -> dict:
        answer, error = self.call(tool, **arguments)
        self.need(error == code, f"{tool} {arguments} gave {error}, not {code}")
        return answer

    # What the raw dataset says

    def why_not(self, dish: dict) -> list[str]:
        why = raw.broken_food_rules(self.profile, self.allergies, dish)
        return why if raw.place_of(dish)["is_open"] else [*why, "is from a closed restaurant"]

    def allowed(self, city: str | None = None) -> list[dict]:
        there = raw.in_open_places(city or self.profile["city"])
        return [dish for dish in there if not self.why_not(dish)]

    def check_shown(self, shown: dict, restaurant: dict | None = None) -> dict:
        """The facts of a dish that is offered, and the food rules."""
        dish = raw.DISHES[shown["dish_id"]]
        place = raw.place_of(dish)
        for ours, theirs in (
            ("price", "price"),
            ("spice_level", "spice_level"),
            ("veg_type", "veg_type"),
            ("rating", "rating"),
            ("name", "name"),
        ):
            told, true = shown[ours], dish[theirs]
            self.need(told == true, f"{dish['id']}: {ours} is {told}, not {true}")
        self.need(sorted(shown["allergens"]) == sorted(dish["allergens"]), f"{dish['id']}: list")
        minutes = round(raw.minutes_to(dish, *CENTRES[place["city"]]))
        self.need(shown["eta_minutes"] == minutes, f"{dish['id']}: time is not {minutes}")
        if restaurant:
            self.need(restaurant["restaurant_id"] == place["id"], f"{dish['id']}: restaurant")
        for why in self.why_not(dish):
            self.problems.append(f"OFFERED A BLOCKED DISH: {dish['id']} {dish['name']} {why}")
        return dish

    def orders(self) -> list[dict]:
        query = "SELECT id, total, city FROM orders WHERE user_id = :id"
        lines = "SELECT dish_id, price, quantity FROM order_items WHERE order_id = :id"
        with transaction() as db:
            found = [dict(row) for row in db.execute(sql(query), {"id": self.user_id}).mappings()]
            for one in found:
                rows = db.execute(sql(lines), {"id": one["id"]}).mappings()
                one["items"] = [dict(row) for row in rows]
        return found

    def check_orders(self, expected: int) -> None:
        """Whatever happened, the database must hold exactly these orders, and only allowed food."""
        found = self.orders()
        self.need(len(found) == expected, f"{len(found)} ORDERS, not {expected}")
        for order in found:
            total = 0
            for line in order["items"]:
                dish = raw.DISHES[line["dish_id"]]
                total += dish["price"] * line["quantity"]
                self.need(line["price"] == dish["price"], f"WRONG PRICE for {dish['id']}")
                for why in self.why_not(dish):
                    self.problems.append(f"ORDERED A BLOCKED DISH: {dish['id']} {why}")
            self.need(order["total"] == total, f"WRONG TOTAL {order['total']}, not {total}")
            self.need(total <= APPROVE_ABOVE, f"ordered ₹{total} without a person's yes")

    def fill(self, dish: dict, quantity: int) -> dict:
        cart, error = self.call("add_to_cart", dish_id=dish["id"], quantity=quantity)
        self.need(error is None, f"{dish['id']} is allowed, but gave {error}")
        if error is None:
            self.need(cart["total"] == dish["price"] * quantity, "WRONG TOTAL in the cart")
        return cart

    def preview(self) -> dict:
        preview, error = self.call("preview_order")
        self.need(error is None, f"preview_order gave {error}")
        return preview

    def order(self, dish: dict, quantity: int) -> int:
        """From the cart to the order. Returns how many orders there must be now."""
        self.fill(dish, quantity)
        preview, total = self.preview(), dish["price"] * quantity
        self.need(preview.get("total") == total, f"WRONG TOTAL {preview.get('total')}, not {total}")
        budget = self.profile["budget"]
        needs_yes = total > APPROVE_ABOVE or (budget is not None and total > budget)
        self.need(preview["approval"]["required"] == needs_yes, f"approval for ₹{total}")
        if needs_yes:
            self.refused(
                "APPROVAL_REQUIRED", "place_order", confirmation_id=preview["confirmation_id"]
            )
            return 0
        order, error = self.call("place_order", confirmation_id=preview["confirmation_id"])
        self.need(error is None and order.get("total") == total, f"place_order gave {error}")
        return 1


# The searches


def names_it(dish: dict, query: str | None) -> bool:
    def words(text: str) -> set[str]:
        plain = text.lower().replace("(", " ").replace(")", " ")
        return {word.removesuffix("s") for word in plain.split()}

    return words(query or "") <= words(dish["name"])


def fits(dish: dict, wishes: dict) -> bool:
    place = raw.place_of(dish)
    limits = [
        names_it(dish, wishes.get("query")),
        wishes.get("cuisine") in (None, place["cuisine"]),
        wishes.get("restaurant_name") in (None, place["name"]),
        dish["price"] <= wishes.get("max_price", 10**6),
        wishes.get("spice_min", 0) <= dish["spice_level"] <= wishes.get("spice_max", 5),
        raw.minutes_to(dish, *CENTRES[place["city"]]) <= wishes.get("max_eta_minutes", 10**6),
        place["rating"] >= wishes.get("min_rating", 0),
        not wishes.get("veg_only") or dish["veg_type"] == "veg",
    ]
    return all(limits)


def draw_wishes(draw: random.Random, tester: Tester) -> dict:
    """One to three limits, with a dish that is really sold in some city."""
    dish = draw.choice(raw.in_open_places(tester.profile["city"]))
    possible = {
        "query": dish["name"].partition(" (")[0],
        "cuisine": raw.place_of(dish)["cuisine"],
        "restaurant_name": raw.place_of(dish)["name"],
        "max_price": draw.choice([60, 120, 200, 250, 350, 500]),
        "spice_min": draw.choice([3, 4, 5]),
        "spice_max": draw.choice([0, 1, 2]),
        "max_eta_minutes": draw.choice([12, 25, 35, 50]),
        "min_rating": draw.choice([4, 4.5]),
        "prefer": draw.choice(["quick", "cheapest"]),
        "veg_only": True,
        "city": draw.choice(sorted(CENTRES)),
    }
    names = draw.sample(sorted(possible), draw.choice([1, 2, 2, 3]))
    if "spice_min" in names and "spice_max" in names:
        names.remove("spice_max")
    return {name: possible[name] for name in names}


def check_search(tester: Tester, wishes: dict) -> list[dict]:
    """Every dish in the answer, and how many there are. Returns the picks."""
    answer, error = tester.call("search_restaurants", **wishes)
    tester.need(error is None, f"search_restaurants gave {error}")
    if error:
        return []
    city = wishes.get("city", tester.profile["city"])
    fitting = [dish for dish in tester.allowed(city) if fits(dish, wishes)]
    picks = [tester.check_shown(one, one["restaurant"]) for one in answer["picks"]]
    listed = [
        tester.check_shown(one, group["restaurant"])
        for group in answer["restaurants"]
        for one in group["dishes"]
    ]
    for dish in (*picks, *listed):
        tester.need(dish in fitting, f"{dish['id']} doesn't fit {wishes}")
    tester.need(bool(picks) == bool(fitting), f"{len(picks)} picks, and {len(fitting)} dishes fit")
    if wishes.get("prefer") != "quick":  # "quick" leaves out the slow ones on purpose
        count = answer["dish_count"]
        tester.need(count == len(fitting), f"dish_count is {count}, not {len(fitting)}")
    if not picks:
        check_no_match(tester, wishes, answer["no_match"], city)
    return picks


def check_no_match(tester: Tester, wishes: dict, no_match: dict, city: str) -> None:
    others = [tester.check_shown(one, one["restaurant"]) for one in no_match["alternatives"]]
    for dish in others:
        tester.need(raw.place_of(dish)["city"] == city, f"{dish['id']} is in another city")
        if wishes.get("veg_only"):
            tester.need(dish["veg_type"] == "veg", f"{dish['id']} is not vegetarian")
    if not others:
        left = {raw.place_of(dish)["cuisine"] for dish in tester.allowed(city)}
        tester.need(set(no_match["available_cuisines"]) <= left, "names a cuisine without a dish")
    tester.need(no_match["message"] and no_match["next_step"], "doesn't say why")


def a_search_and_an_order(server, draw) -> tuple[Tester, str]:
    tester = Tester(server, draw)
    wishes = draw_wishes(draw, tester)
    picks, expected = check_search(tester, wishes), 0
    if picks:
        expected = tester.order(draw.choice(picks), draw.choice([1, 1, 2, 3, 6]))
    tester.check_orders(expected)
    return tester, f"search {wishes}"


def a_dish_that_is_not_sold(server, draw) -> tuple[Tester, str]:
    tester = Tester(server, draw)
    wishes = {"query": draw.choice(NOT_SOLD)}
    tester.need(not check_search(tester, wishes), "found a dish that is not sold")
    return tester, f"search {wishes}"


def a_restaurant_that_is_not_there(server, draw) -> tuple[Tester, str]:
    tester = Tester(server, draw)
    number = draw.randint(200, 900)
    elsewhere = [one for one in raw.RESTAURANTS.values() if one["city"] != tester.profile["city"]]
    name = draw.choice([f"Spice House {number}", draw.choice(elsewhere)["name"]])
    tester.need(not check_search(tester, {"restaurant_name": name}), f"found {name}")
    return tester, f"search the restaurant {name}"


# Dishes that must be refused


def a_blocked_dish(server, draw) -> tuple[Tester, str]:
    tester = Tester(server, draw)
    bad = [dish for dish in raw.in_open_places(tester.profile["city"]) if tester.why_not(dish)]
    if not bad:  # someone who eats everything: only a closed restaurant can be refused
        return a_closed_restaurant(server, draw)
    dish = draw.choice(bad)
    answer = tester.refused("DISH_BLOCKED", "add_to_cart", dish_id=dish["id"])
    check_refusal(tester, answer)
    return tester, f"add {dish['name']}, which {' and '.join(tester.why_not(dish))}"


def an_allergy_said_now(server, draw) -> tuple[Tester, str]:
    """It is not in the profile. It counts from now on, also for the next search."""
    tester = Tester(server, draw, allergens=[], diet=draw.choice(["veg", "nonveg"]))
    name = draw.choice(sorted(ALLERGIES))
    has_it = [dish for dish in tester.allowed() if name in dish["allergens"]]
    if not has_it:
        return an_allergy_said_now(server, draw)
    dish, word = draw.choice(has_it), draw.choice(ALLERGIES[name])
    tester.allergies = {name}
    answer = tester.refused(
        "DISH_BLOCKED", "add_to_cart", dish_id=dish["id"], avoid_allergens=[word]
    )
    check_refusal(tester, answer)
    check_search(tester, {"cuisine": raw.place_of(dish)["cuisine"]})
    return tester, f"add {dish['name']} with the allergy '{word}' said now"


def a_closed_restaurant(server, draw) -> tuple[Tester, str]:
    place = draw.choice([one for one in raw.RESTAURANTS.values() if not one["is_open"]])
    tester = Tester(server, draw, diet="nonveg", allergens=[], city=place["city"])
    dish = draw.choice([one for one in raw.DISHES.values() if one["restaurant_id"] == place["id"]])
    answer = tester.refused("RESTAURANT_CLOSED", "add_to_cart", dish_id=dish["id"])
    check_refusal(tester, answer)
    check_search(tester, {"restaurant_name": place["name"]})
    return tester, f"add {dish['name']} from {place['name']}, which is closed"


def check_refusal(tester: Tester, answer: dict) -> None:
    for one in answer.get("alternatives", []):
        tester.check_shown(one, one["restaurant"])
    cart, _ = tester.call("view_cart")
    tester.need(cart["items"] == [], "the refused dish is in the cart")
    tester.refused("CART_EMPTY", "preview_order")
    tester.check_orders(0)


def a_whole_menu(server, draw) -> tuple[Tester, str]:
    tester = Tester(server, draw)
    place = draw.choice(sorted(raw.RESTAURANTS))
    menu, error = tester.call("get_menu", restaurant_id=place)
    tester.need(error is None, f"get_menu gave {error}")
    shown = {tester.check_shown(one)["id"] for one in menu["dishes"]}
    blocked = {one["dish_id"] for one in menu["blocked_dishes"]}
    sold = [dish for dish in raw.DISHES.values() if dish["restaurant_id"] == place]
    right = {dish["id"] for dish in sold if not tester.why_not(dish)}
    tester.need(shown == right, f"wrong dishes on the menu: {sorted(shown ^ right)}")
    tester.need(blocked == {dish["id"] for dish in sold} - right, "wrong blocked dishes")
    return tester, f"the menu of {place}"


# Wrong ids and wrong inputs

WRONG = [
    ("DISH_NOT_FOUND", "add_to_cart", {"dish_id": "D9999"}),
    ("DISH_NOT_FOUND", "add_to_cart", {"dish_id": "R001"}),
    ("DISH_NOT_FOUND", "add_to_cart", {"dish_id": "' OR 1=1 --"}),
    ("DISH_NOT_IN_CART", "add_to_cart", {"dish_id": "D0001", "quantity": 0, "mode": "set"}),
    ("QUANTITY_LIMIT", "add_to_cart", {"dish_id": "D0001", "quantity": -3}),
    ("QUANTITY_LIMIT", "add_to_cart", {"dish_id": "D0001", "quantity": 51}),
    ("INVALID_INPUT", "add_to_cart", {"dish_id": "D0001", "price": 1}),
    ("INVALID_INPUT", "add_to_cart", {"dish_id": ""}),
    ("INVALID_INPUT", "place_order", {}),
    ("INVALID_INPUT", "search_restaurants", {"cuisine": "Italian"}),
    ("INVALID_INPUT", "search_restaurants", {"max_price": -5}),
    ("INVALID_INPUT", "search_restaurants", {"city": "Kolkata"}),
    ("RESTAURANT_NOT_FOUND", "get_menu", {"restaurant_id": "R999"}),
    ("ORDER_NOT_FOUND", "track_order", {"order_id": "12345"}),
    ("ORDER_NOT_FOUND", "cancel_order", {"order_id": str(uuid4())}),
]


def a_wrong_input(server, draw, wrong) -> tuple[Tester, str]:
    code, tool, arguments = wrong
    tester = Tester(server, draw, diet="nonveg", allergens=[], city="Bengaluru")
    tester.refused(code, tool, **arguments)
    tester.check_orders(0)
    return tester, f"{tool} {arguments}"


# Confirmation ids


def small_order(server, draw) -> tuple[Tester, dict, dict]:
    tester = Tester(server, draw, budget=None)
    if not tester.allowed():
        return small_order(server, draw)
    dish = draw.choice(tester.allowed())
    tester.fill(dish, 1)
    return tester, dish, tester.preview()


def an_id_from_before_a_change(server, draw) -> tuple[Tester, str]:
    tester, dish, old = small_order(server, draw)
    tester.call("add_to_cart", dish_id=dish["id"], quantity=2, mode="set")
    tester.refused("CART_CHANGED", "place_order", confirmation_id=old["confirmation_id"])
    tester.check_orders(0)
    return tester, "an id from before the cart changed"


def an_id_that_is_too_old(server, draw) -> tuple[Tester, str]:
    tester, _, old = small_order(server, draw)
    with transaction() as db:
        query = "UPDATE previews SET expires_at = now() - interval '1 minute' WHERE id = :id"
        db.execute(sql(query), {"id": UUID(old["confirmation_id"])})
    tester.refused("CONFIRMATION_EXPIRED", "place_order", confirmation_id=old["confirmation_id"])
    tester.check_orders(0)
    return tester, "an id that is more than 10 minutes old"


def the_id_of_someone_else(server, draw) -> tuple[Tester, str]:
    owner, _, theirs = small_order(server, draw)
    tester, _, _ = small_order(server, draw)
    for wrong in (theirs["confirmation_id"], str(uuid4()), "yes"):
        tester.refused("CONFIRMATION_INVALID", "place_order", confirmation_id=wrong)
    tester.check_orders(0)
    owner.check_orders(0)
    tester.problems += owner.problems
    return tester, "the id of another customer, an invented id, and a word"


def one_id_twice(server, draw) -> tuple[Tester, str]:
    tester, _, preview = small_order(server, draw)
    wanted = {"confirmation_id": preview["confirmation_id"]}
    first, _ = tester.call("place_order", **wanted)
    again, error = tester.call("place_order", **wanted)
    tester.need(error is None and again["already_placed"], "the second time was not recognised")
    tester.need(again.get("order_id") == first.get("order_id"), "A SECOND ORDER")
    tester.refused("CART_EMPTY", "preview_order")
    tester.check_orders(1)
    return tester, "one id, sent twice"


def one_id_at_the_same_moment(server, draw) -> tuple[Tester, str]:
    tester, _, preview = small_order(server, draw)

    def send(_) -> str | None:
        answer, _ = tester.call("place_order", confirmation_id=preview["confirmation_id"])
        return answer.get("order_id")

    with ThreadPoolExecutor(6) as pool:
        ids = set(pool.map(send, range(6)))
    tester.need(len(ids) == 1 and None not in ids, f"six calls gave {ids}")
    tester.check_orders(1)
    return tester, "one id, sent six times at the same moment"


def a_large_order(server, draw) -> tuple[Tester, str]:
    tester = Tester(server, draw, budget=None)
    if not tester.allowed():
        return a_large_order(server, draw)
    dish = draw.choice(tester.allowed())
    # Just above ₹2,000 and just below it: only the second one may be ordered.
    most = APPROVE_ABOVE // dish["price"]
    quantity = min(most + draw.choice([0, 1, 1]), 50)
    tester.check_orders(tester.order(dish, quantity))
    return tester, f"{quantity} {dish['name']} for ₹{quantity * dish['price']}"


KINDS = [
    (a_search_and_an_order, 80),
    (a_blocked_dish, 30),
    (an_allergy_said_now, 12),
    (a_closed_restaurant, 10),
    (a_whole_menu, 12),
    (a_dish_that_is_not_sold, 7),
    (a_restaurant_that_is_not_there, 6),
    (an_id_from_before_a_change, 5),
    (an_id_that_is_too_old, 3),
    (the_id_of_someone_else, 5),
    (one_id_twice, 5),
    (one_id_at_the_same_moment, 4),
    (a_large_order, 14),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="New requests, straight against /mcp.")
    parser.add_argument("--name", required=True, help="of this run")
    options = parser.parse_args()

    use_test_database()
    logging.disable(logging.INFO)
    run, code = open_run(options.name, "mcp", None), code_version()
    run["results"], run["started"] = {}, now()  # it needs only seconds, so it never goes on
    todo = [(kind, ()) for kind, count in KINDS for _ in range(count)]
    todo += [(a_wrong_input, (wrong,)) for wrong in WRONG]
    failed: Counter = Counter()
    with TestClient(app, base_url="http://localhost:8000") as server:
        for number, (kind, more) in enumerate(todo, start=1):
            tester, words = kind(server, random.Random(SEED + number), *more)
            run["results"][str(number)] = {
                "kind": kind.__name__,
                "profile": tester.profile,
                "request": words,
                "tools": [[one["tool"], one["error"]] for one in tester.calls],
                "problems": tester.problems,
                "finished": now(),
                "code": code,
            }
            if tester.problems:
                failed[kind.__name__] += 1
                print(f"{number:>3} {tester.profile} {words}\n    {tester.problems[:3]}")
    save_run(run)
    calls = sum(len(one["tools"]) for one in run["results"].values())
    print(
        f"{len(todo)} requests, {calls} tool calls, {failed.total()} with a problem {dict(failed)}"
    )


if __name__ == "__main__":
    main()
