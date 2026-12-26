"""What people see of a tool call, and what the AI gets back from it.

A person sees one readable line. The AI gets a short version of the answer: fewer words cost less
of the free quota, and links for the approval page are not its business.
"""

import json

from app.services.chat_state import ShownDish

WORKING = {
    "search_restaurants": "Searching the menus...",
    "get_menu": "Reading the menu...",
    "add_to_cart": "Changing your cart...",
    "view_cart": "Looking at your cart...",
    "preview_order": "Checking your order...",
    "track_order": "Looking for your order...",
    "cancel_order": "Cancelling your order...",
}
STATUS_IN_WORDS = {
    "PLACED": "placed",
    "ACCEPTED": "accepted by the restaurant",
    "PREPARING": "being cooked",
    "OUT_FOR_DELIVERY": "on its way",
    "DELIVERED": "delivered",
    "CANCELLED": "cancelled",
}
DISH_FIELDS = ("dish_id", "name", "price", "veg_type", "spice_level", "rating", "eta_minutes")
CART_FIELDS = ("dish_id", "name", "price", "quantity", "line_total")


def count(number: int, thing: str) -> str:
    return f"{number} {thing}" + ("" if number == 1 else "es" if thing.endswith("sh") else "s")


def working_line(tool: str) -> str:
    return WORKING.get(tool, "Working...")


def done_line(tool: str, answer: dict) -> str:
    match tool:
        case "search_restaurants":
            picks = len(answer["picks"])
            found = f"found {count(picks, 'dish')} for you" if picks else "nothing fits"
            return f"Searched the menus: {found}"
        case "get_menu":
            return f"Checked the menu: {count(len(answer['dishes']), 'safe dish')}"
        case "add_to_cart" | "view_cart":
            done = "Changed your cart" if tool == "add_to_cart" else "Looked at your cart"
            return f"{done}: {count(answer['item_count'], 'item')}, ₹{answer['total']}"
        case "preview_order":
            return f"Checked your order: ₹{answer['total']}"
        case "track_order":
            return f"Your order is {STATUS_IN_WORDS[answer['status']]}"
        case "cancel_order":
            return "Cancelled your order"
    return "Done"


def read_error(text: str) -> dict:
    """The error answer of our tools: {"code", "message", "next_step", ...}."""
    try:
        error = json.loads(text)
    except ValueError:
        return {}
    return error if isinstance(error, dict) else {}


def failed_line(error: dict) -> str:
    # These messages are for the AI: they name input fields.
    if error.get("code") in (None, "INVALID_INPUT", "UNKNOWN_TOOL"):
        return "That didn't work"
    return error["message"]


# For the AI


def short_dish(dish: dict, fields: tuple[str, ...] = DISH_FIELDS) -> dict:
    short = {name: dish[name] for name in fields}
    if dish.get("reasons"):
        short["blocked_because"] = [reason["message"] for reason in dish["reasons"]]
    if place := dish.get("restaurant"):
        short["restaurant"] = short_restaurant(place)
    return short


def short_restaurant(place: dict) -> dict:
    fields = ("restaurant_id", "name", "cuisine", "rating", "low_rating", "is_open")
    return {name: place[name] for name in fields}


def without_empty(answer: dict) -> dict:
    return {name: value for name, value in answer.items() if value not in (None, [], "")}


CART_IS_EMPTY = (
    "Empty now. It worked: don't call it again. The page tells the person, so don't say it."
)


def for_the_ai(tool: str, answer: dict) -> dict:
    match tool:
        case "search_restaurants":
            no_match = answer["no_match"]
            short = {
                "picks": [short_dish(dish) for dish in answer["picks"]],
                "city_note": answer["city_note"],
                "allergy_note": answer["allergy_note"],
                "restaurant_not_found": answer["restaurant_not_found"],
                "no_match": no_match and short_problem(with_buttons(no_match)),
            }
            if answer["named_restaurant"]:
                short["named_restaurant"] = short_restaurant(answer["named_restaurant"])
                short["dishes_there"] = [
                    short_dish(dish) for match in answer["restaurants"] for dish in match["dishes"]
                ]
            return without_empty(short) or {"picks": []}
        case "get_menu":
            return without_empty(
                {
                    "restaurant": short_restaurant(answer["restaurant"]),
                    "picks": [dish["dish_id"] for dish in answer["picks"]],
                    "dishes": [
                        short_dish(dish, ("dish_id", "name", "price", "spice_level"))
                        for dish in answer["dishes"]
                    ],
                    "blocked_dishes": [
                        short_dish(dish, ("name",)) for dish in answer["blocked_dishes"]
                    ],
                    "city_note": answer["city_note"],
                }
            )
        case "add_to_cart" | "view_cart":
            place = answer["restaurant"]
            if not answer["items"]:  # else it gets no word about the dish that has just gone
                return {"cart": CART_IS_EMPTY, "total": 0, "can_order": False}
            return without_empty(
                {
                    "restaurant": place and place["name"],
                    "items": [short_dish(item, CART_FIELDS) for item in answer["items"]],
                    "total": answer["total"],
                    "can_order": answer["can_order"],
                    "city_note": answer["city_note"],
                    "allergy_note": answer["allergy_note"],
                }
            )
        case "track_order" | "cancel_order":
            fields = ("order_id", "status", "can_cancel", "restaurant_name", "total", "placed_at")
            return {name: answer[name] for name in (*fields, "eta_minutes")}
    # preview_order: the page shows the card, and our own code asks the question.
    return {"shown_to_the_person": True, "total": answer.get("total")}


def with_buttons(no_match: dict) -> dict:
    """Genie's page has a button for each cuisine. Claude and Cursor have none, so only they
    get the list and are told to name the cuisines."""
    if not no_match["available_cuisines"]:
        return no_match
    next_step = (
        "Say clearly why. The cuisines they can order are shown as buttons: don't list them."
    )
    return {**no_match, "available_cuisines": [], "next_step": next_step}


def short_problem(problem: dict) -> dict:
    """A refused dish or an empty search, with what to offer instead."""
    ours = ("reasons", "allergy_note")  # our code says the note itself
    short = without_empty({name: value for name, value in problem.items() if name not in ours})
    if "alternatives" in short:
        short["alternatives"] = [short_dish(dish) for dish in short["alternatives"]]
    return short


# For the saved state


def offered_dishes(tool: str, answer: dict) -> list[ShownDish]:
    """The dishes that Genie is going to offer now, in their order."""
    dishes = answer.get("picks") or answer.get("alternatives") or []
    if not dishes and answer.get("no_match"):
        dishes = answer["no_match"]["alternatives"]
    return [
        ShownDish(
            dish_id=dish["dish_id"],
            name=dish["name"],
            price=dish["price"],
            restaurant_id=dish["restaurant"]["restaurant_id"],
            restaurant_name=dish["restaurant"]["name"],
            spice_level=dish["spice_level"],
        )
        for dish in dishes
    ]
