"""Our own three labels for kinds of dishes.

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


def tags_of(dish_name: str) -> list[str]:
    return [tag for tag, names in TAGS.items() if base_name(dish_name) in names]
