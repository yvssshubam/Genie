"""One shape for every failed tool call: {"code", "message", "next_step", ...}."""

import json

from mcp_types import CallToolResult, TextContent
from pydantic import ValidationError

from app.config import site_url
from app.policy.restaurant_text import clean_name
from app.services.errors import AppError, TooManyTries

OFFER_ALTERNATIVES = (
    "Tell the person why, and offer the dishes in alternatives if there are any. "
    "Add one only after they choose it."
)

# What the AI should do now. Newer errors bring their own next_step, which wins over these.
NEXT_STEPS = {
    "INVALID_INPUT": "Correct the input and call the tool again.",
    "DISH_BLOCKED": f"{OFFER_ALTERNATIVES} There is no way to order a blocked dish.",
    "DISH_UNAVAILABLE": OFFER_ALTERNATIVES,
    "RESTAURANT_CLOSED": OFFER_ALTERNATIVES,
    "DISH_NOT_FOUND": "Call search_restaurants or get_menu, and use a dish_id from the answer.",
    "RESTAURANT_NOT_FOUND": "Call search_restaurants, and use a restaurant_id from the answer.",
    "DISH_NOT_IN_CART": "Call view_cart to see what is in the cart.",
    "QUANTITY_LIMIT": "Tell the person the limit and ask for a smaller number.",
    "CART_RESTAURANT_CONFLICT": (
        "Ask the person. Only after a yes, call add_to_cart again with replace_cart true."
    ),
    "CART_EMPTY": "Add a dish with add_to_cart first.",
    "ORDER_NOT_FOUND": "Use the order_id that place_order returned.",
    "TOO_LATE_TO_CANCEL": "Tell the person. track_order shows where the order is now.",
    "TOO_MANY_TRIES": "Wait for retry_after seconds, then try again.",
    "PROFILE_NOT_SET_UP": f"Ask the person to open {site_url()}/setup and finish the profile.",
    "UNKNOWN_TOOL": "Call tools/list to see the tools.",
    "SERVER_ERROR": "Try once more. If it fails again, tell the person.",
}
OTHER_NEXT_STEP = "Tell the person what the message says."


def explain_app_error(error: AppError) -> dict:
    answer = {
        "code": error.code,
        "message": error.message,
        "next_step": NEXT_STEPS.get(error.code, OTHER_NEXT_STEP),
        **error.details,
    }
    if isinstance(error, TooManyTries):
        answer["retry_after"] = error.retry_after
    return answer


def explain_input_error(error: ValidationError) -> dict:
    """Names each wrong field and what is wrong with it. The values are never repeated."""
    problems = [
        f"{clean_name('.'.join(str(part) for part in one['loc']))}: {one['msg']}"
        for one in error.errors(include_input=False, include_url=False)[:5]
    ]
    return explain_app_error(AppError(422, "INVALID_INPUT", "; ".join(problems)))


def failed(answer: dict) -> CallToolResult:
    """Only as text. Some clients check structured content against the tool's normal output."""
    text = json.dumps(answer, ensure_ascii=False)
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)
