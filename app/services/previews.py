"""The preview of an order, and a person's yes to it.

A preview is an exact, saved copy. Its random id, the confirmation id, proves that it was shown.
It does not prove that a person said yes: that is the approval, and only our website writes one.
"""

from datetime import timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import site_url
from app.db.models import Approval, Cart, Dish, Order, Preview, Profile, Restaurant
from app.policy.approval import (
    IS_THAT_OKAY,
    ApprovalMode,
    approval_reasons,
    needs_a_person,
    over_budget,
)
from app.policy.location import placeholder_address
from app.policy.ranking import Option
from app.policy.restaurant_text import clean_name
from app.policy.safety import Status, plain
from app.services.answers import ReasonInfo, show_blocked_dish
from app.services.assistant_words import for_an_assistant
from app.services.cart_rows import find_cart, load_quantities, lock_cart
from app.services.chat_rows import move_preview
from app.services.errors import AppError
from app.services.no_match import can_order
from app.services.order_answers import (
    ASK_ADDRESS,
    ApprovalInfo,
    PreviewAnswer,
    PreviewLine,
    PreviewPage,
    show_approval_reasons,
)
from app.services.profiles import change_profile, lock_profile, require_profile
from app.services.search import allergy_note, city_note, load_options, why_blocked

PREVIEW_LIFETIME = timedelta(minutes=10)
ApprovalMethod = Literal["page", "button", "typed"]
PREVIEW_AGAIN = "Make a new preview, show it to the person, and ask again."


# Making a preview


def preview_order(db: Session, user_id: UUID, mode: ApprovalMode) -> PreviewAnswer:
    """Checks the whole cart again and saves an exact copy of it. Nothing is ordered."""
    cart = lock_cart(db, user_id)
    profile = require_profile(db, user_id)
    return show_preview(save_preview(db, profile, cart, mode), mode)


def save_preview(
    db: Session,
    profile: Profile,
    cart: Cart,
    mode: ApprovalMode,
    other_city_address: str | None = None,
) -> Preview:
    """`other_city_address` comes with the first yes, for food from another city."""
    quantities = load_quantities(db, cart)
    if not quantities:
        raise AppError(409, "CART_EMPTY", "Your cart is empty.")
    options = load_options(db, profile, Dish.id.in_(quantities))
    refuse_blocked(options)
    restaurant = options[0].restaurant  # a cart holds food from one restaurant only
    address_text, deliver_to, question = delivery_place(
        profile, restaurant, mode, other_city_address
    )
    items = copy_items(options, quantities)
    total = sum(item["line_total"] for item in items)
    # The question already says that the restaurant is far away.
    far_away = city_note(profile, restaurant.city) if question is None else None
    preview = Preview(
        user_id=profile.user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        profile_version=profile.version,
        restaurant_id=restaurant.id,
        restaurant_name=clean_name(restaurant.name),
        city=restaurant.city,
        items=items,
        total=total,
        # Everything comes together, so the slowest dish decides both times.
        prep_minutes=max(option.dish.prep_minutes for option in options),
        eta_minutes=round(max(option.eta_minutes for option in options)),
        notes=[note for note in (far_away, *allergy_notes(profile, cart, options)) if note],
        approval_reasons=approval_reasons(total, profile.budget),
        address_text=address_text,
        deliver_to=deliver_to,
        question=question,
        expires_at=func.now() + PREVIEW_LIFETIME,
    )
    db.add(preview)
    db.flush()
    return preview


def refuse_blocked(options: list[Option]) -> None:
    """Every dish must be safe, open and available, exactly as when it was added."""
    blocked = [option for option in options if not can_order(option)]
    if not blocked:
        return
    reasons = {reason.message: reason for option in blocked for reason in why_blocked(option)}
    is_safe = all(option.verdict.status == Status.SAFE for option in blocked)
    raise AppError(
        409,
        why_blocked(blocked[0])[0].code if is_safe else "DISH_BLOCKED",
        " ".join(["This can't be ordered.", *reasons]),
        blocked_dishes=[
            show_blocked_dish(option, why_blocked(option)).model_dump() for option in blocked
        ],
        next_step="Take these dishes out of the cart, or choose others. Then preview again.",
    )


def copy_items(options: list[Option], quantities: dict[str, int]) -> list[dict]:
    """The lines of the order as they are now, in the order of the cart."""
    dishes = {option.dish.id: option.dish for option in options}
    return [
        PreviewLine(
            dish_id=dish_id,
            name=clean_name(dishes[dish_id].name),
            price=dishes[dish_id].price,
            quantity=quantity,
            line_total=dishes[dish_id].price * quantity,
            spice_level=dishes[dish_id].spice_level,
        ).model_dump()
        for dish_id, quantity in quantities.items()
    ]


def delivery_place(
    profile: Profile, restaurant: Restaurant, mode: ApprovalMode, other_city_address: str | None
) -> tuple[str | None, str, str | None]:
    """The address, a label without it, and the question to ask when the address is missing."""
    city = restaurant.city
    is_home = city == profile.city
    address = profile.address_text if is_home else other_city_address
    if address:
        return address, f"{'Home' if is_home else 'Another address'}, {city}", None
    if mode == "contract":  # nobody is there to answer, so a test token is never asked
        address = placeholder_address(city)
        return address, address, None
    if is_home:
        question = ASK_ADDRESS
    else:
        question = f"{city_note(profile, city)} Are you ordering for someone in {city}?"
    return None, f"Not chosen yet, {city}", question


def allergy_notes(profile: Profile, cart: Cart, options: list[Option]) -> list[str | None]:
    """What the person should know about allergies before saying yes."""
    if cart.avoid_allergens:
        names = ", ".join(plain(name) for name in cart.avoid_allergens)
        first = f"Also avoiding: {names} (you said this in chat)."
    else:
        first = "You haven't told us about any allergies." if profile.allergens is None else None
    return [first, allergy_note(options)]


# Checking a preview again


def lock_preview(db: Session, user_id: UUID, confirmation_id: str) -> Preview | None:
    """This person's preview, or None. Always lock the cart first, so nobody waits in a circle."""
    return find_preview(db, user_id, confirmation_id, lock=True)


def find_preview(
    db: Session, user_id: UUID, confirmation_id: str, lock: bool = False
) -> Preview | None:
    try:
        preview_id = UUID(confirmation_id)
    except ValueError:
        return None
    query = select(Preview).filter_by(id=preview_id, user_id=user_id)
    return db.scalar(query.with_for_update() if lock else query)


def order_of(db: Session, preview: Preview) -> Order | None:
    return db.scalar(select(Order).filter_by(preview_id=preview.id))


def check_still_true(db: Session, cart: Cart | None, preview: Preview) -> None:
    """Refuses a preview when anything is different from what the person saw."""
    if preview.replaced_by:
        new_id = str(preview.replaced_by)
        raise AppError(
            409,
            "CONFIRMATION_REPLACED",
            "The delivery address was added, so there is a new preview.",
            confirmation_id=new_id,
            approval_url=approval_url(new_id),
            next_step="Use the new confirmation id.",
        )
    if preview.expires_at <= db.scalar(select(func.now())):
        raise AppError(
            409,
            "CONFIRMATION_EXPIRED",
            "This preview is more than 10 minutes old.",
            next_step=PREVIEW_AGAIN,
        )
    if cart is None or cart.version != preview.cart_version:
        raise AppError(
            409,
            "CART_CHANGED",
            "The cart changed after this preview.",
            next_step=PREVIEW_AGAIN,
        )
    profile = require_profile(db, preview.user_id)
    if profile.version != preview.profile_version:
        raise stale(["profile"], "Your food rules or your delivery place")

    quantities = {item["dish_id"]: item["quantity"] for item in preview.items}
    options = load_options(db, profile, Dish.id.in_(quantities))
    refuse_blocked(options)
    now = copy_items(options, quantities)
    changed = [
        name
        for name in ("price", "name")
        if [item[name] for item in now] != [item[name] for item in preview.items]
    ]
    if changed:
        raise stale(changed, f"The {' and the '.join(changed)} of a dish")


def stale(changed: list[str], what: str) -> AppError:
    return AppError(
        409,
        "PREVIEW_STALE",
        f"{what} changed after this preview.",
        changed=changed,
        next_step=PREVIEW_AGAIN,
    )


def check_address(preview: Preview) -> None:
    """No order and no approval while the question about the address is open."""
    if preview.question:
        raise AppError(
            409,
            "ADDRESS_REQUIRED",
            preview.question,
            approval_url=approval_url(str(preview.id)),
            next_step="Ask the person to open approval_url and to type the address there.",
        )


def check_approval(db: Session, preview: Preview, mode: ApprovalMode) -> None:
    if not needs_a_person(mode, preview.approval_reasons):
        return
    if mode == "human" and db.get(Approval, preview.id):
        return
    if mode == "human":
        budget = require_profile(db, preview.user_id).budget
        answer = for_an_assistant(show_preview(preview, mode), budget)
        raise AppError(
            403,
            "APPROVAL_REQUIRED",
            "This order isn't approved yet.",
            tell_the_customer=answer.tell_the_customer,
            reasons=[],
            approval_url=answer.approval.url,
            expires_at=preview.expires_at.isoformat(),
            next_step=(
                "Tell the customer every sentence in tell_the_customer, and ask them to open "
                "approval_url. Approving there places the order. When they say it is done, call "
                "place_order again to get it. Don't ask for another yes."
            ),
        )
    reasons = show_approval_reasons(preview.approval_reasons)
    raise AppError(
        403,
        "APPROVAL_REQUIRED",
        " ".join(["A person must approve this order.", *(reason.message for reason in reasons)]),
        reasons=[reason.model_dump() for reason in reasons],
        approval_url=None,
        expires_at=preview.expires_at.isoformat(),
        next_step="A test token can't finish this order. Make the order smaller.",
    )


# What a person does on our website. Never call these from a tool or because an AI asks for it.


def give_address(
    db: Session, user_id: UUID, confirmation_id: str, address_text: str
) -> PreviewPage:
    """Answers the preview's question. It makes a new preview, and never an order.

    The person's own home address is saved for next time. An address in another city is only
    for this one order.
    """
    cart = lock_cart(db, user_id)
    profile = lock_profile(db, user_id)
    old = require_preview(db, user_id, confirmation_id)
    check_still_true(db, cart, old)
    if old.question is None:
        raise AppError(409, "ADDRESS_NOT_NEEDED", "This order already has an address.")
    address = address_text.strip()
    if not address:
        raise AppError(422, "ADDRESS_REQUIRED", "Please type the delivery address.")
    if old.city == profile.city:
        change_profile(profile, address_text=address)
        new = save_preview(db, profile, cart, "human")
    else:
        new = save_preview(db, profile, cart, "human", other_city_address=address)
    old.replaced_by = new.id
    db.flush()
    move_preview(db, old.id, new.id)  # if Genie showed the old one, the chat shows the new one
    return preview_page(db, user_id, str(new.id))


def approve(
    db: Session,
    user_id: UUID,
    confirmation_id: str,
    method: ApprovalMethod,
    reasons: list[str] | None = None,
) -> None:
    """Saves the person's yes to exactly this preview. Any later change makes it useless.

    `reasons`: what the person was warned about, when it is not what the preview says.
    """
    preview = require_open_preview(db, user_id, confirmation_id)
    if order_of(db, preview):
        return  # a second tap on the button
    if db.get(Approval, preview.id) is None:
        db.add(
            Approval(
                preview_id=preview.id,
                amount=preview.total,
                reasons=preview.approval_reasons if reasons is None else reasons,
                method=method,
            )
        )
        db.flush()


def require_open_preview(db: Session, user_id: UUID, confirmation_id: str) -> Preview:
    """A preview that can be ordered now, or that was ordered already."""
    cart = lock_cart(db, user_id)
    preview = require_preview(db, user_id, confirmation_id)
    if order_of(db, preview) is None:
        check_still_true(db, cart, preview)
        check_address(preview)
    return preview


def why_closed(db: Session, user_id: UUID, preview_id: UUID) -> AppError | None:
    """Why this order must not be shown again. None: it is still true. A missing address doesn't
    count: the page asks for it."""
    try:
        require_open_preview(db, user_id, str(preview_id))
    except AppError as error:
        return None if error.code == "ADDRESS_REQUIRED" else error
    return None


def require_preview(db: Session, user_id: UUID, confirmation_id: str) -> Preview:
    preview = lock_preview(db, user_id, confirmation_id)
    if preview is None:
        raise preview_not_found()
    return preview


def preview_not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "We can't find this page.")


# Showing a preview


def approval_url(preview_id: str) -> str:
    """The link alone gives no access: the page needs the login of the same person."""
    return f"{site_url()}/approve/{preview_id}"


def show_preview(preview: Preview, mode: ApprovalMode) -> PreviewAnswer:
    preview_id = str(preview.id)
    return PreviewAnswer(
        confirmation_id=preview_id,
        restaurant_id=preview.restaurant_id,
        restaurant_name=preview.restaurant_name,
        city=preview.city,
        items=preview.items,
        total=preview.total,
        eta_minutes=preview.eta_minutes,
        deliver_to=preview.deliver_to,
        notes=preview.notes,
        question=preview.question,
        approval=ApprovalInfo(
            required=needs_a_person(mode, preview.approval_reasons),
            reasons=show_approval_reasons(preview.approval_reasons),
            url=approval_url(preview_id) if mode == "human" else None,
        ),
        expires_at=preview.expires_at,
    )


def preview_page(db: Session, user_id: UUID, confirmation_id: str) -> PreviewPage:
    """For the approval page. Opening it only reads: nothing is approved."""
    preview = find_preview(db, user_id, confirmation_id)
    if preview is None:
        raise preview_not_found()
    order = order_of(db, preview)
    answer = show_preview(preview, "human")
    if over := over_budget(preview.total, require_profile(db, user_id).budget):
        for reason in answer.approval.reasons:
            if reason.code == "OVER_BUDGET":
                reason.message = f"{over} {IS_THAT_OKAY}"
    return PreviewPage(
        **answer.model_dump(exclude={"items"}),
        items=preview.items,
        address_text=preview.address_text,
        order_id=str(order.id) if order else None,
        replaced_by=str(preview.replaced_by) if preview.replaced_by else None,
        problem=None if order else find_problem(db, preview),
    )


def find_problem(db: Session, preview: Preview) -> ReasonInfo | None:
    try:
        check_still_true(db, find_cart(db, preview.user_id), preview)
    except AppError as error:
        return ReasonInfo(code=error.code, message=error.message)
    return None
