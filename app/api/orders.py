"""The approval page and the order page. No AI is involved in anything here."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.api.profile import Address
from app.api.visitor import CurrentUserId, check_origin
from app.db.session import transaction
from app.services import orders, previews
from app.services.order_answers import OrderAnswer, OrderList, OrderPage, PlacedOrder, PreviewPage

router = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])


class DeliveryAddress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_text: Address


@router.post("/previews", status_code=201)
def make_preview(user_id: CurrentUserId) -> PreviewPage:
    with transaction() as db:
        preview = previews.preview_order(db, user_id, "human")
        return previews.preview_page(db, user_id, preview.confirmation_id)


@router.get("/previews/{preview_id}")
def show_preview(preview_id: str, user_id: CurrentUserId) -> PreviewPage:
    """Opening the page approves nothing."""
    with transaction() as db:
        return previews.preview_page(db, user_id, preview_id)


@router.post("/previews/{preview_id}/address")
def give_address(preview_id: str, body: DeliveryAddress, user_id: CurrentUserId) -> PreviewPage:
    """The first yes, for another city or a missing address. The answer is a new preview."""
    with transaction() as db:
        return previews.give_address(db, user_id, preview_id, body.address_text)


@router.post("/previews/{preview_id}/approve")
def approve(preview_id: str, user_id: CurrentUserId) -> PlacedOrder:
    """The "Approve and place order" button. It is a website route on purpose: no AI can call it."""
    with transaction() as db:
        return orders.approve_and_place(db, user_id, preview_id)


@router.get("/orders")
def show_orders(user_id: CurrentUserId) -> OrderList:
    with transaction() as db:
        return orders.list_orders(db, user_id)


@router.get("/orders/{order_id}")
def show_order(order_id: str, user_id: CurrentUserId) -> OrderPage:
    with transaction() as db:
        return orders.order_page(db, user_id, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, user_id: CurrentUserId) -> OrderAnswer:
    with transaction() as db:
        return orders.cancel_order(db, user_id, order_id)
