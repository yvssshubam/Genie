"""The open menu, the restaurants and the search form, for people who look around themselves."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.visitor import CurrentUserId
from app.db.session import transaction
from app.genie.weather_offer import weather_offer
from app.policy.restaurant_text import CUISINES
from app.policy.weather_offer import WeatherOffer
from app.policy.wishes import Wishes
from app.services import menu_pages, search
from app.services.answers import MenuAnswer, RestaurantList, SearchAnswer
from app.services.menu_pages import CuisinePage, FirstPage
from app.services.profiles import require_profile

router = APIRouter(prefix="/api")

SPICE = {"mild": (None, 2), "spicy": (4, None)}  # lowest and highest level


@router.get("/menu")
def first_page(user_id: CurrentUserId) -> FirstPage:
    with transaction() as db:
        return menu_pages.first_page(db, require_profile(db, user_id))


@router.get("/menu/cuisine")
def cuisine_page(user_id: CurrentUserId, name: Literal[tuple(CUISINES)]) -> CuisinePage:
    """A bookmark of the menu."""
    with transaction() as db:
        return menu_pages.cuisine_page(db, require_profile(db, user_id), name)


@router.get("/menu/weather")
def offer_for_the_weather(user_id: CurrentUserId) -> WeatherOffer | None:
    """The page asks for it after the first page is there. None: there is nothing to offer."""
    return weather_offer(user_id)


@router.get("/restaurants")
def restaurants(user_id: CurrentUserId) -> RestaurantList:
    with transaction() as db:
        return search.list_restaurants(db, require_profile(db, user_id))


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user_id: CurrentUserId) -> MenuAnswer:
    with transaction() as db:
        return search.get_menu(db, require_profile(db, user_id), restaurant_id, Wishes())


@router.get("/search")
def search_dishes(
    user_id: CurrentUserId,
    query: Annotated[str | None, Query(max_length=100)] = None,
    spice: Literal["mild", "spicy"] | None = None,
    max_price: Annotated[int | None, Query(ge=1, le=100_000)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=1, le=1000)] = None,
) -> SearchAnswer:
    """The search form. It needs no AI. The saved food rules are always used, as in the tools."""
    spice_min, spice_max = SPICE[spice] if spice else (None, None)
    wishes = Wishes(
        query=query or None,
        spice_min=spice_min,
        spice_max=spice_max,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
    )
    with transaction() as db:
        return search.search_restaurants(db, require_profile(db, user_id), wishes)
