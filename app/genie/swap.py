"""Swapping a dish: "swap the paneer for something less spicy".

The AI passes on the words. Our code finds the dish in the cart, compares with its real spice and
price, and looks in the same restaurant. The cart changes only after the person picks a dish.
"""

from app.genie.cart_changes import different_names, dish_to_change
from app.genie.find import LIMITS, SPICE_CLUES, STAYS, Find, combine
from app.genie.words import list_words
from app.policy.chat_words import compares, names_swap, narrows, plain_words, wants_more
from app.policy.restaurant_text import clean_name
from app.policy.wishes import split_words
from app.services.answers import CartAnswer, CartLine
from app.services.chat_state import ChatState, Choice, Swap

# "Swap it", "that one": these words name no dish.
NO_NAME = split_words("it this that these those them the my a one dish order food cart")
MOST_SPICE = 5


def plan_swap(
    memory: ChatState,
    text: str,
    now: dict,
    swap_out: str,
    cart: CartAnswer,
    last_changed: str | None,
) -> Find | None:
    """What to search for when the message is about a dish in the cart. None: it is not.

    `now` holds the AI's inputs. `swap_out` are the words for the old dish, or "".
    """
    than = compares(text)
    new = {name: value for name, value in now.items() if name not in ("restaurant_name", "city")}
    if than and is_old_name(new.get("query"), swap_out, text):
        new.pop("query")
    if goes_on(memory, text, new):
        return go_on(memory, new, than, cart, is_more=wants_more(text))
    if not is_about_the_cart(memory, text, new, swap_out, last_changed):
        return None
    if not names_swap(text) and not can_be_in(cart, words_for_the_dish(swap_out, text)):
        return None  # "not too spicy" is a wish, and so is "no paneer" when the cart has none
    if not cart.items:
        if memory.last_search:
            return None
        words = "Your cart is empty, so there is nothing to swap. What would you like?"
        return Find({}, question="kind", words=words)

    asked = words_for_the_dish(swap_out, text)
    if asked:
        items = find_in_cart(cart.items, asked)
    else:
        only = dish_to_change(cart.items, last_changed)
        items = [only] if only else cart.items
    if len(items) == 1:
        return find_instead(memory, make_swap(items[0], new, than), cart)
    if items:
        return which_one("Which one shall I swap?", items, new, than)
    return not_there(clean_name(swap_out), cart, new, than)


def is_old_name(query: str | None, swap_out: str, text: str) -> bool:
    """An AI may send the old dish as the new one too: "paneer" for "something less spicy than the
    paneer". Not when they said it twice: "swap the paneer for a cheaper paneer"."""
    words = split_words(query or "")
    said = [word.removesuffix("s") for word in plain_words(text).split()]
    return bool(words) and words <= split_words(swap_out) and all(said.count(w) < 2 for w in words)


# Is it about a dish in the cart?


def goes_on(memory: ChatState, text: str, new: dict) -> bool:
    """ "Not these" or "cheaper", while the dishes for a swap are on the screen."""
    if memory.swap is None or memory.swap.anywhere or names_swap(text):
        return False
    only_limits = bool(new) and all(name in LIMITS for name in new)
    return wants_more(text) or narrows(text) or only_limits


def is_about_the_cart(
    memory: ChatState, text: str, new: dict, swap_out: str, last_changed: str | None
) -> bool:
    """ "Something less spicy" alone means the dishes on the screen. When there are none, or a
    dish was added after them, it means the dish in the cart."""
    if names_swap(text):
        return bool(swap_out or compares(text))
    if not compares(text):
        return bool(swap_out)  # in other words, or in another language
    list_is_open = memory.last_search is not None and last_changed is None
    return not list_is_open and not ("query" in new or "cuisine" in new)


# Which dish in the cart?


def words_for_the_dish(swap_out: str, text: str) -> set[str]:
    """Only words that the person wrote, when there are any. An AI sends "Kadai Paneer" for "the
    paneer", also when there are two paneer dishes."""
    words = split_words(swap_out) - NO_NAME
    return (words & split_words(text)) or words


def can_be_in(cart: CartAnswer, words: set[str]) -> bool:
    """Is there a dish that they can mean? Without words, any dish can be the one."""
    return bool(cart.items) and (not words or bool(find_in_cart(cart.items, words)))


def find_in_cart(items: list[CartLine], words: set[str]) -> list[CartLine]:
    """The dishes with all the words in their name, else those with at least one of them."""
    names = {item.dish_id: split_words(item.name) | {item.dish_id.lower()} for item in items}
    with_all = [item for item in items if words <= names[item.dish_id]]
    return with_all or [item for item in items if words & names[item.dish_id]]


def which_one(words: str, items: list[CartLine], new: dict, than: list[str]) -> Find:
    names = different_names(items)
    choices = [
        Choice(label=names[item.dish_id], how="swap", swap=make_swap(item, new, than))
        for item in items
    ]
    return Find({}, question="cart", words=words, choices=choices)


def not_there(asked: str, cart: CartAnswer, new: dict, than: list[str]) -> Find:
    there = list_words([f"{item.quantity} {item.name}" for item in cart.items], "and")
    question = "Shall I swap that?" if len(cart.items) == 1 else "Which one shall I swap?"
    words = f"There is no {asked} in your cart. You have {there}. {question}"
    return which_one(words, cart.items, new, than)


# What should the new dish be?


def make_swap(old: CartLine, new: dict, than: list[str]) -> Swap:
    return Swap(
        dish_id=old.dish_id, search=compared(new, than, old.price, old.spice_level), than=than
    )


def compared(new: dict, than: list[str], price: int, spice: int) -> dict:
    """ "Less spicy" and "cheaper" as real limits. An AI's own numbers for them don't count."""
    search = dict(new)
    if "less_spicy" in than or "spicier" in than:
        search = {name: value for name, value in search.items() if name not in SPICE_CLUES}
        search |= {"spice_max": spice - 1} if "less_spicy" in than else {"spice_min": spice + 1}
    if "cheaper" in than:
        search["max_price"] = min(price - 1, search.get("max_price", price))
    return search


def go_on(memory: ChatState, new: dict, than: list[str], cart: CartAnswer, is_more: bool) -> Find:
    """The same swap with other dishes, or with one more wish. "Cheaper" now means cheaper than
    the dishes on the screen."""
    if is_more or not memory.results:
        return find_instead(memory, memory.swap, cart, is_more=True)
    return find_instead(memory, changed_swap(memory, new, than), cart)


def changed_swap(memory: ChatState, new: dict, than: list[str]) -> Swap:
    swap = memory.swap
    prices = sorted(dish.price for dish in memory.results)
    spice = max(dish.spice_level for dish in memory.results)
    more = compared(new, than, prices[len(prices) // 2], spice)
    all_than = list(dict.fromkeys([*swap.than, *than]))
    return Swap(dish_id=swap.dish_id, search=combine(swap.search, more), than=all_than)


def find_instead(memory: ChatState, swap: Swap, cart: CartAnswer, is_more: bool = False) -> Find:
    """The search in the same restaurant. The limits they gave before still count."""
    old = next((item for item in cart.items if item.dish_id == swap.dish_id), None)
    if old is None:
        return Find({}, question="cart", words="That dish is not in your cart any more.")
    if words := nothing_can_be(old, swap.search):
        return Find({}, question="cart", words=words)

    before = memory.last_search or {}
    kept = {name: before[name] for name in STAYS if name in before}
    names_taste = any(name in swap.search for name in ("query", *SPICE_CLUES))
    if not names_taste:
        kept |= {name: before[name] for name in SPICE_CLUES if name in before}
    search = kept | swap.search
    if "max_price" in kept:
        search["max_price"] = min(kept["max_price"], search["max_price"])
    search |= {"restaurant_name": cart.restaurant.name, "city": cart.restaurant.city}

    # A dish that they have already is no new dish, unless they named it.
    named = "query" in swap.search
    excluded = [old.dish_id] if named else [item.dish_id for item in cart.items]
    if is_more:
        excluded += memory.seen
    return Find(search, excluded, is_more=is_more, swap=swap, old=old)


def nothing_can_be(old: CartLine, search: dict) -> str | None:
    if search.get("spice_max", 0) < 0:
        end = "nothing is less spicy"
    elif search.get("spice_min", 0) > MOST_SPICE:
        end = "nothing is spicier"
    else:
        return None
    return f"{old.name} is Spice {old.spice_level} already, so {end}. It stays in your cart."


def swap_words(old_name: str, new_name: str, old_total: int, total: int) -> str:
    """Said by our code after the swap, so that a higher price is never a surprise."""
    words = f"I swapped {old_name} for {new_name}."
    if total > old_total:
        words += f" The total went up from ₹{old_total} to ₹{total}."
    return words
