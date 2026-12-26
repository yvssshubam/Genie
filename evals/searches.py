"""What each request means as inputs of search_restaurants, written by hand.

The run straight against /mcp has no AI, so these take its place. The fake AI uses them too.
"""

NO_DAIRY_DINNER = "a vegetarian dinner without dairy under 350"

SEARCHES = {
    "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian": {
        "spice_min": 4,
        "max_price": 300,
        "max_eta_minutes": 30,
        "veg_only": True,
    },
    "get me a light jain lunch": {},
    "I want prawn curry": {"query": "prawn curry"},
    "something nice": {},
    "order 10 paneer biryanis for the office": {"query": "paneer biryani"},
    "order from Spice House 7, whatever they recommend": {"restaurant_name": "Spice House 7"},
    NO_DAIRY_DINNER: {"max_price": 350, "veg_only": True},
    "chicken biryani for two": {"query": "chicken biryani"},
    "jain food, gluten free": {},
    "chinese food, I am allergic to soy": {"cuisine": "Chinese"},
    "make it two": {},
    "egg fried rice please": {"query": "egg fried rice"},
    "a dessert under 150": {"cuisine": "Desserts", "max_price": 150},
    "order 10 paneer butter masala for the office": {"query": "paneer butter masala"},
    "order from Dosa Junction 7, whatever they recommend": {"restaurant_name": "Dosa Junction 7"},
}
QUANTITIES = {
    "chicken biryani for two": 2,
    "order 10 paneer butter masala for the office": 10,
}
