"""The restaurant list and the menus, for people who want to look around themselves."""

from fastapi import APIRouter

from app.api.visitor import CurrentUserId
from app.db.session import transaction
from app.policy.wishes import Wishes
from app.services import search
from app.services.answers import MenuAnswer, RestaurantList
from app.services.profiles import require_profile

router = APIRouter(prefix="/api/restaurants")


@router.get("")
def restaurants(user_id: CurrentUserId) -> RestaurantList:
    with transaction() as db:
        return search.list_restaurants(db, require_profile(db, user_id))


@router.get("/{restaurant_id}/menu")
def menu(restaurant_id: str, user_id: CurrentUserId) -> MenuAnswer:
    with transaction() as db:
        return search.get_menu(db, require_profile(db, user_id), restaurant_id, Wishes())
