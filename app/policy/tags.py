"""Our own labels for kinds of dishes, and the types of dish that count as similar.

They are not in the dataset. They only help to find suggestions, and are never used for
safety, price or ordering.
"""

from app.policy.safety import base_name

TAGS = {
    "creamy": {"Butter Chicken", "Paneer Butter Masala", "Dal Makhani", "Kadai Paneer"},
    "street_snack": {
        "Pani Puri",
        "Bhel Puri",
        "Dabeli",
        "Vada Pav",
        "Pav Bhaji",
        "Medu Vada",
        "Sprouts Chaat",
    },
    "sweet": {"Gulab Jamun", "Rasmalai", "Chocolate Brownie", "Fruit Custard", "Peanut Chikki"},
}

# Two dishes with the same one of these words in their names are the same type of dish.
DISH_TYPES = {"biryani", "dosa", "puri", "rice", "salad"}


def dish_types_in(text: str) -> set[str]:
    """ "Egg Fried Rice" is a kind of rice."""
    words = base_name(text).lower().split()
    return DISH_TYPES & {word.removesuffix("s") for word in words}


def tags_of(dish_name: str) -> list[str]:
    return [tag for tag, names in TAGS.items() if base_name(dish_name) in names]
