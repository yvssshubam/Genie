"""Changes to the cart that our own code decides: "make it two".

The AI only passes on the person's words. Which dish they mean comes from the cart itself.
"""

from app.genie.find import LIMITS, Find
from app.policy.chat_words import number_in_words
from app.services.answers import CartAnswer, CartLine
from app.services.chat_state import ChatState, Choice


def dish_to_change(items: list[CartLine], last_changed: str | None) -> CartLine | None:
    """The only dish in the cart, or the one that Genie has just added or changed. None: ask."""
    if len(items) == 1:
        return items[0]
    return next((item for item in items if item.dish_id == last_changed), None)


def ask_which(items: list[CartLine], quantity: int) -> tuple[str, list[Choice]]:
    """The question and its buttons, when several dishes could be meant."""
    words = f"Which one do you want {number_in_words(quantity)} of?"
    names = different_names(items)
    return words, [
        Choice(label=names[item.dish_id], how="quantity", dish_id=item.dish_id, quantity=quantity)
        for item in items
    ]


TAKE_IT_OUT = "Yes, take it out"


def ask_which_to_remove(items: list[CartLine]) -> tuple[str, list[Choice]]:
    if len(items) == 1:
        yes = Choice(label=TAKE_IT_OUT, how="remove", dish_id=items[0].dish_id)
        return "Shall I take it out?", [yes]
    names = different_names(items)
    return "Which one shall I take out?", [
        Choice(label=names[item.dish_id], how="remove", dish_id=item.dish_id) for item in items
    ]


def different_names(items: list[CartLine]) -> dict[str, str]:
    """A label for each dish. One restaurant can sell two dishes with the same name, so what is
    different about them is added: the price, then the spice, then the rating."""
    labels = {item.dish_id: item.name for item in items}
    for more in (
        lambda item: f", ₹{item.price}",
        lambda item: f", Spice {item.spice_level}",
        lambda item: f", rated {item.rating}",
        lambda item: f" ({item.dish_id})",
    ):
        names = list(labels.values())
        for item in items:
            if names.count(labels[item.dish_id]) > 1:
                labels[item.dish_id] += more(item)
    return labels


def ask_what(memory: ChatState, quantity: int) -> Find:
    """The cart is empty. We ask what they like, and remember the number for the next dish."""
    memory.pending_quantity = quantity
    before = memory.last_search or {}
    limits = {name: before[name] for name in LIMITS if name in before}
    words = f"Your cart is empty. What would you like {number_in_words(quantity)} of?"
    return Find(limits, question="kind", words=words)


def above_named_price(memory: ChatState, cart: CartAnswer, budget: int | None) -> str | None:
    """They named a price for a dish, and the new total is higher. The budget has its own words."""
    limit = (memory.last_search or {}).get("max_price")
    if limit is None or cart.total <= limit or (budget and cart.total > budget):
        return None
    return f"The total is ₹{cart.total}, ₹{cart.total - limit} over the ₹{limit} you named."
