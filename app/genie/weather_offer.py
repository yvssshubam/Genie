"""The weather offer in Genie's box on the first menu page. It only reads, and changes nothing."""

from uuid import UUID

from app.db.session import transaction
from app.genie.shortcuts import FIXED
from app.genie.waiter import within_budget
from app.policy.weather_offer import WeatherOffer, choose_offer
from app.services.orders import count_active_orders
from app.services.profiles import require_profile
from app.services.search import make_wishes, search_restaurants
from app.services.weather import weather_in


def weather_offer(user_id: UUID) -> WeatherOffer | None:
    with transaction() as db:
        city = require_profile(db, user_id).city
        if count_active_orders(db, user_id):
            return None
    weather = weather_in(city)  # no database connection is held while we wait for it
    offer = choose_offer(city, weather) if weather else None
    return offer if offer and finds_a_dish(user_id, offer.wish) else None


def finds_a_dish(user_id: UUID, wish: str) -> bool:
    """The same search as after the tap, with the saved food rules and budget."""
    with transaction() as db:
        profile = require_profile(db, user_id)
        search, _ = within_budget(FIXED[wish.casefold()], profile.budget)
        return bool(search_restaurants(db, profile, make_wishes(search)).picks)
