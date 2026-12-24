"""Which dishes count as the same type, to offer something similar when a dish can't be ordered.

We chose these five words. A dish belongs to a type only when the word is in its own name in the
dataset, never by our choice. They are not used for safety, price or ordering.
"""

from app.policy.safety import base_name

# Two dishes with the same one of these words in their names are the same type of dish.
DISH_TYPES = {"biryani", "dosa", "puri", "rice", "salad"}


def dish_types_in(text: str) -> set[str]:
    """ "Egg Fried Rice" is a kind of rice."""
    words = base_name(text).lower().split()
    return DISH_TYPES & {word.removesuffix("s") for word in words}
