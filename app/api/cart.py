"""The cart page: see the cart, clear it, and remove an allergy that was said in the chat."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.visitor import CurrentUserId, check_origin
from app.db.session import transaction
from app.services import cart
from app.services.answers import CartAfterRemoval, CartAnswer

router = APIRouter(prefix="/api/cart", dependencies=[Depends(check_origin)])


class ChatAllergy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allergy: str = Field(max_length=100)  # one of the cart's avoid_allergens


@router.get("")
def show(user_id: CurrentUserId) -> CartAnswer:
    with transaction() as db:
        return cart.view_cart(db, user_id)


@router.post("/clear")
def clear(user_id: CurrentUserId) -> CartAnswer:
    with transaction() as db:
        return cart.clear_cart(db, user_id)


@router.post("/remove-allergy")
def remove_allergy(body: ChatAllergy, user_id: CurrentUserId) -> CartAfterRemoval:
    """The only way to remove one. It is a website route on purpose: no AI can call it."""
    with transaction() as db:
        return cart.remove_chat_allergy(db, user_id, body.allergy)
