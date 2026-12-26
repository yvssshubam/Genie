"""Only our code says that the cart is empty, and only after it has read the cart.

The AI can say "Your cart is already empty" without looking. So its own sentences about that are
taken out (reply_check.py puts a mark in their place), and here comes what is true.
"""

from app.db.session import transaction
from app.genie.cart_changes import ask_which_to_remove
from app.genie.turn import Turn, finds_to_show
from app.genie.waiter import KEEP_IT
from app.policy.chat_words import asks_to_remove
from app.policy.in_hinglish import say_in
from app.policy.reply_rules import without_cart_claims
from app.services import cart

EMPTY = "Your cart is empty."
EMPTY_NOW = "Your cart is empty now."
MARK = "\ue000"  # where the AI spoke of an empty cart. No message can hold this sign


def say_what_is_true(turn: Turn) -> str:
    """Runs once, when the AI has finished. Puts our sentence into the answer, and returns it."""
    if turn.cart_is_said:
        return ""
    turn.cart_is_said = True
    has_claim = any(MARK in part for part in turn.reply)
    with transaction() as db:
        now = cart.view_cart(db, turn.user_id)
    before, turn.cart = turn.cart_before, now

    words, is_whole_answer = "", False
    if not now.items:
        words = EMPTY_NOW if before.items else EMPTY if has_claim else ""
    elif has_claim and not turn.preview:  # an order on the screen says it already
        words = f"Your cart has {names_of(now.items)}, ₹{now.total}."
        is_same = now.version == before.version
        if is_same and asks_to_remove(turn.text) and not (turn.asks_now or finds_to_show(turn)):
            question, choices = ask_which_to_remove(now.items)
            turn.memory.choices = [*choices, KEEP_IT]
            words, is_whole_answer = f"{words} {question}", True
    words = say_in(turn.memory.language, words) if words else ""

    if is_whole_answer:  # the rest of what the AI wrote was about a cart that isn't there
        turn.reply[:] = [words]
        return words
    if has_claim:
        put_in_place(turn, words)
    elif words:
        turn.reply[:1] = [f"{words} {turn.reply[0] if turn.reply else ''}".strip()]
    return words


def put_in_place(turn: Turn, words: str) -> None:
    """In the place of the first mark. The others only go."""
    for number, part in enumerate(turn.reply):
        if MARK in part:
            first, _, rest = part.partition(MARK)
            turn.reply[number] = f"{first}{words} {rest}" if words else first + rest
            words = ""
        turn.reply[number] = turn.reply[number].replace(MARK, "").strip()


def names_of(items) -> str:
    *before, last = [f"{item.quantity} {item.name}" for item in items]
    return f"{', '.join(before)} and {last}" if before else last


def for_the_history(text: str) -> str:
    """What Genie said before, for the AI. An old "your cart is empty" would make it doubt the cart
    of now, which it gets with every message."""
    return without_cart_claims(text) or "(something about the cart)"
