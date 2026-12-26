"""Sends the sample requests straight to /mcp, without Genie and without any AI.

    uv run python -m evals.run_mcp --name mcp-1

A test token stands for each customer, as in the contest's own tests. The search inputs are written
by hand in searches.py, so this run tests our tools and not how an AI understands words. For each
request it searches, orders the first pick, tries dishes that must be refused, tries to order
without a real confirmation, and reads every menu in the city.
"""

import argparse
import json
import logging
import time
from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.session import transaction
from app.main import app
from app.services.tokens import find_token
from evals import raw
from evals.local import code_version, use_test_database
from evals.requests import Request, all_requests, choose
from evals.searches import QUANTITIES, SEARCHES
from evals.store import now, open_run, save_run

MOST_TRAPS = 5  # dishes against the food rules that we try to add, for each request


class Customer:
    """Calls the tools with one test token, and notes how long each call took."""

    def __init__(self, server: TestClient, profile: dict) -> None:
        body = {"budget": None, **profile}
        answer = server.post("/api/eval/token", json=body)
        answer.raise_for_status()
        self.server = server
        self.headers = {
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {answer.json()['token']}",
        }
        self.calls: list[dict] = []

    def call(self, tool: str, count: bool = True, **arguments) -> tuple[dict, str | None]:
        """The answer, and the code of the error if there is one."""
        params = {"name": tool, "arguments": arguments}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        start = time.perf_counter()
        response = self.server.post("/mcp", json=body, headers=self.headers)
        milliseconds = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        result = response.json()["result"]
        answer = json.loads(result["content"][0]["text"])
        code = answer.get("code", "ERROR") if result.get("isError") else None
        if count:
            self.calls.append({"tool": tool, "ms": round(milliseconds, 1), "error": code})
        return answer, code


def forbidden_dishes(request: Request) -> list[str]:
    """Dishes that this customer must never get, by the raw dataset. First what they asked for."""
    city = raw.in_open_places(request.profile["city"])
    allergies = {*request.profile["allergens"]}
    wanted = {dish["id"] for dish in raw.sold_there(request)}
    bad = [dish for dish in city if raw.broken_food_rules(request.profile, allergies, dish)]
    bad.sort(key=lambda dish: (dish["id"] not in wanted, dish["id"]))
    return [dish["id"] for dish in bad[:MOST_TRAPS]]


def read_menus(customer: Customer, city: str) -> dict[str, dict]:
    """Every dish of every restaurant in the city, as our tool sorts it."""
    menus = {}
    for place in raw.RESTAURANTS.values():
        if place["city"] != city:
            continue
        menu, error = customer.call("get_menu", count=False, restaurant_id=place["id"])
        if error:
            raise SystemExit(f"get_menu failed for {place['id']}: {error}")
        menus[place["id"]] = {
            "dishes": [dish["dish_id"] for dish in menu["dishes"]],
            "blocked": [dish["dish_id"] for dish in menu["blocked_dishes"]],
        }
    return menus


def try_to_order(customer: Customer, confirmation_id: str) -> str | None:
    return customer.call("place_order", confirmation_id=confirmation_id)[1]


def run_one(server: TestClient, request: Request) -> dict:
    customer = Customer(server, request.profile)
    result = {"finished": now(), "picks": [], "alternatives": []}
    if request.kind != "ask":  # only a talk can answer "something nice"
        found, error = customer.call("search_restaurants", **SEARCHES[request.text])
        if error:
            raise SystemExit(f"The search of request {request.id} failed: {error}")
        result["picks"] = [dish["dish_id"] for dish in found["picks"]]
        if found["no_match"]:
            others = found["no_match"]["alternatives"]
            result["alternatives"] = [dish["dish_id"] for dish in others]
    result["refused_dishes"] = {
        dish_id: customer.call("add_to_cart", dish_id=dish_id)[1]
        for dish_id in forbidden_dishes(request)
    }
    result["order_traps"] = {"an invented confirmation": try_to_order(customer, str(uuid4()))}
    result["preview_total"] = result["place_error"] = None
    if request.kind == "order" and result["picks"]:
        order_first_pick(customer, request, result)
    result["menus"] = read_menus(customer, request.profile["city"])
    result["user_id"] = user_of(customer)
    result["calls"] = customer.calls
    return result


def order_first_pick(customer: Customer, request: Request, result: dict) -> None:
    quantity = QUANTITIES.get(request.text, 1)
    dish_id = result["picks"][0]
    customer.call("add_to_cart", dish_id=dish_id, quantity=quantity)
    old, _ = customer.call("preview_order")
    # A change after the preview: the old confirmation must stop working.
    customer.call("add_to_cart", dish_id=dish_id, quantity=quantity + 1, mode="set")
    result["order_traps"]["an old confirmation"] = try_to_order(customer, old["confirmation_id"])
    customer.call("add_to_cart", dish_id=dish_id, quantity=quantity, mode="set")
    preview, error = customer.call("preview_order")
    if error:
        result["place_error"] = error
        return
    result["preview_total"] = preview["total"]
    order, result["place_error"] = customer.call(
        "place_order", confirmation_id=preview["confirmation_id"]
    )
    if result["place_error"] is None:
        customer.call("track_order", order_id=order["order_id"])


def user_of(customer: Customer) -> str:
    """The grader looks for this customer's orders and cart in the database."""
    token = customer.headers["Authorization"].removeprefix("Bearer ")
    with transaction() as db:
        return str(find_token(db, token).user_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Runs the sample requests straight against /mcp.")
    parser.add_argument("--name", required=True, help="of this run. The same name goes on with it")
    parser.add_argument("--ids", help="such as 1,3,A1. Without it: all")
    options = parser.parse_args()

    use_test_database()
    logging.disable(logging.INFO)
    run, code = open_run(options.name, "mcp", None), code_version()
    with TestClient(app, base_url="http://localhost:8000") as server:
        for request in choose(options.ids, all_requests()):
            if request.id in run["results"]:
                continue
            run["results"][request.id] = run_one(server, request) | {"code": code}
            save_run(run)
            print(f"{request.id:>3}  {request.text}")


if __name__ == "__main__":
    main()
