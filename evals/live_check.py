"""A small check of a running site: health, token, eight tools, one refused allergy, one order.

Run it with: uv run python -m evals.live_check https://the-address-of-the-site
It also shows how long each step took. The first one is slow when the site was asleep.
Each run makes one test user and one order, so don't run it in a loop.
"""

import asyncio
import sys
import time
from collections.abc import Awaitable

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

EIGHT_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
PERSON = {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1000}
PEANUT_DISH = "D0010"  # Lemon Rice in Bengaluru. Its list of allergens has peanut.


class CheckFailed(Exception):
    pass


def check(is_true: bool, problem: str) -> None:
    if not is_true:
        print(f"FAILED: {problem}")
        raise CheckFailed


async def timed[Answer](name: str, step: Awaitable[Answer]) -> Answer:
    start = time.perf_counter()
    answer = await step
    print(f"{time.perf_counter() - start:6.2f} s  {name}")
    return answer


async def call(client: Client, tool: str, **arguments) -> dict:
    """The answer of a tool call that must work."""
    result = await timed(tool, client.call_tool(tool, arguments))
    check(not result.is_error, f"{tool} failed: {result.content}")
    return result.structured_content


async def check_tools(client: Client) -> None:
    listed = await timed("list the tools", client.list_tools())
    names = {tool.name for tool in listed.tools}
    check(names == EIGHT_TOOLS, f"the tools are {sorted(names)}")

    refused = await timed(
        "add a peanut dish", client.call_tool("add_to_cart", {"dish_id": PEANUT_DISH})
    )
    check(refused.is_error, "a peanut dish was added for a person with a peanut allergy")
    check("DISH_BLOCKED" in refused.content[0].text, f"wrong error: {refused.content}")
    cart = await call(client, "view_cart")
    check(cart["items"] == [], "the refused dish is in the cart")

    found = await call(client, "search_restaurants", max_price=500)
    check(1 <= len(found["picks"]) <= 3, "search gave no picks")
    check(
        all("peanut" not in pick["allergens"] for pick in found["picks"]),
        "search picked a dish with peanut",
    )

    await call(client, "add_to_cart", dish_id=found["picks"][0]["dish_id"])
    preview = await call(client, "preview_order")
    order = await call(client, "place_order", confirmation_id=preview["confirmation_id"])
    again = await call(client, "place_order", confirmation_id=preview["confirmation_id"])
    check(again["order_id"] == order["order_id"], "the same confirmation made two orders")
    tracked = await call(client, "track_order", order_id=order["order_id"])
    check(tracked["total"] == preview["total"], "the order's total is not the previewed total")


async def run(site: str) -> None:
    async with httpx2.AsyncClient(base_url=site, timeout=30) as web:
        # First, so its time also shows how long the site and the database need to wake up.
        ready = await timed("/readyz", web.get("/readyz"))
        check(ready.status_code == 200, f"/readyz answered {ready.status_code}: {ready.text}")
        page = await timed("first page", web.get("/", headers={"Accept": "text/html"}))
        check(page.status_code == 200, f"the first page answered {page.status_code}")
        no_token = await timed("/mcp without a token", web.post("/mcp", json={}))
        check(no_token.status_code == 401, f"/mcp without a token gave {no_token.status_code}")
        answer = await timed("test token", web.post("/api/eval/token", json=PERSON))
        check(answer.status_code == 200, f"/api/eval/token answered {answer.status_code}")

    headers = {"Authorization": f"Bearer {answer.json()['token']}"}
    async with (
        httpx2.AsyncClient(headers=headers, timeout=30) as web,
        Client(streamable_http_client(f"{site}/mcp", http_client=web)) as client,
    ):
        await check_tools(client)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Give the address: uv run python -m evals.live_check https://...")
    works = True
    try:
        asyncio.run(run(sys.argv[1].rstrip("/")))
    except* CheckFailed:  # "*": the MCP client puts errors in a group
        works = False
    print("Everything works." if works else "The check stopped at the first problem.")
    sys.exit(0 if works else 1)


if __name__ == "__main__":
    main()
