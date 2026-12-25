"""The hidden admin page. Only the emails in the setting ADMIN_EMAILS may use it."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.visitor import CurrentUserId, check_origin
from app.db.session import transaction
from app.services import admin
from app.services.admin import AdminPage, DishStates

router = APIRouter(prefix="/api/admin", dependencies=[Depends(check_origin)])


class SoldOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(max_length=64, pattern=r"^[A-Za-z0-9]+$")
    available: bool


@router.get("")
def open_page(user_id: CurrentUserId) -> AdminPage:
    with transaction() as db:
        admin.require_admin(db, user_id)
        return admin.admin_page(db)


@router.get("/dishes")
def find_dishes(
    user_id: CurrentUserId,
    name: Annotated[str, Query(min_length=1, max_length=100, pattern=r"^[^\x00]*$")],
) -> DishStates:
    with transaction() as db:
        admin.require_admin(db, user_id)
        return admin.find_dishes(db, name.strip())


@router.post("/dish")
def set_dish(body: SoldOut, user_id: CurrentUserId) -> AdminPage:
    with transaction() as db:
        admin.require_admin(db, user_id)
        admin.set_available(db, body.dish_id, body.available)
        return admin.admin_page(db)
