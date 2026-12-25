"""The eight tools. They hold no rules: each one calls the same services as the website.

The text under each function name is what the AI reads to decide when to use the tool.
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from app.db.session import transaction
from app.mcp.auth import current_caller
from app.policy.approval import ApprovalMode
from app.policy.food_rules import sort_allergies
from app.policy.location import CITY_POINTS
from app.policy.restaurant_text import CUISINES
from app.policy.safety import not_covered
from app.policy.wishes import Wishes
from app.services import cart, orders, previews, search
from app.services.answers import CartAnswer, MenuAnswer, SearchAnswer
from app.services.assistant_words import for_an_assistant, search_budget_note
from app.services.order_answers import OrderAnswer, PlacedOrder, PreviewAnswer
from app.services.profiles import require_profile


def check_printable(text: str) -> str:
    """Postgres can't save every character. No id, name or allergy needs an invisible one."""
    if not text.isprintable():
        raise ValueError("must be one line of normal text")
    return text


Id = Annotated[str, Field(min_length=1, max_length=64), AfterValidator(check_printable)]
Words = Annotated[str, Field(max_length=100), AfterValidator(check_printable)]
Allergy = Annotated[str, Field(min_length=1, max_length=50), AfterValidator(check_printable)]
Spice = Annotated[int, Field(ge=0, le=5)]
Rupees = Annotated[int, Field(ge=1, le=100_000)]

ExcludeDishIds = Annotated[
    list[Id], Field(max_length=50, description="Dishes the person said no to.")
]


def search_restaurants(
    query: Annotated[
        Words | None, Field(description="Words from a dish's name, such as 'masala dosa'.")
    ] = None,
    restaurant_name: Annotated[
        Words | None, Field(description="Only when the person names a restaurant.")
    ] = None,
    cuisine: Annotated[
        Literal[tuple(CUISINES)] | None,
        Field(
            description="Sweet or dessert means Desserts. Snack or street food means Street Food."
        ),
    ] = None,
    veg_only: Annotated[
        bool, Field(description="Only vegetarian dishes. The saved diet is always used too.")
    ] = False,
    spice_min: Annotated[
        Spice | None, Field(description="Spicy: 4. Mildly, mild, slightly or thoda spicy: 2.")
    ] = None,
    spice_max: Annotated[
        Spice | None,
        Field(description="Mild or not spicy: 2. Mildly, mild, slightly or thoda spicy: 3."),
    ] = None,
    max_price: Annotated[Rupees | None, Field(description="Rupees for one dish.")] = None,
    max_eta_minutes: Annotated[
        int | None, Field(ge=1, le=1000, description="For a stated time, such as 30 minutes.")
    ] = None,
    min_rating: Annotated[
        float | None, Field(ge=0, le=5, description="Of the restaurant. 'Good' means 4.")
    ] = None,
    prefer: Annotated[
        Literal["quick", "cheapest"] | None,
        Field(description="'quick' when they are in a hurry, 'cheapest' when they want cheap."),
    ] = None,
    exclude_dish_ids: ExcludeDishIds = (),
    city: Annotated[
        Literal[tuple(CITY_POINTS)] | None,
        Field(description="Only when the person names another city than their own."),
    ] = None,
) -> SearchAnswer:
    """Finds dishes this person can order now. All inputs are optional.

    The saved diet, allergies and delivery place are always used, so never ask for them again.
    picks holds the best 0 to 3 dishes: offer these, and say picks_note. picks_are says if they
    are different dishes, or one dish at several restaurants, or versions of one dish at one
    restaurant: then ask which one. more says how many are left: for those, or for "not these",
    search again with the same inputs and all shown dishes in exclude_dish_ids.
    restaurants lists at most 5 restaurants with 3 dishes each. dish_count and restaurant_count say
    how many match in total, and list_is_shortened is true when some are not listed: say so if the
    person asks for everything. get_menu shows all dishes of one restaurant.
    When nothing was found, no_match says why: do what its next_step says.
    Say it once when a restaurant has low_rating true.
    budget_note says that shown dishes cost more than the customer's saved budget: you must pass it
    on to the customer when you show the dishes.
    """
    wishes = Wishes(
        query=query,
        cuisine=cuisine,
        spice_min=spice_min,
        spice_max=spice_max,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
        min_rating=min_rating,
        prefer=prefer,
        exclude_dish_ids=tuple(exclude_dish_ids),
    )
    with transaction() as db:
        caller = current_caller()
        profile = require_profile(db, caller.user_id)
        answer = search.search_restaurants(db, profile, wishes, city, restaurant_name, veg_only)
        if caller.is_assistant:
            answer.budget_note = search_budget_note(answer, profile.budget)
        return answer


def get_menu(
    restaurant_id: Id,
    spice_max: Spice | None = None,
    max_price: Annotated[Rupees | None, Field(description="Rupees for one dish.")] = None,
    exclude_dish_ids: ExcludeDishIds = (),
) -> MenuAnswer:
    """Shows one restaurant's dishes. blocked_dishes can't be ordered: each one says why.

    With a filter, picks holds the best 0 to 3 dishes.
    """
    wishes = Wishes(
        spice_max=spice_max, max_price=max_price, exclude_dish_ids=tuple(exclude_dish_ids)
    )
    with transaction() as db:
        profile = require_profile(db, current_caller().user_id)
        return search.get_menu(db, profile, restaurant_id, wishes)


def add_to_cart(
    dish_id: Id,
    quantity: Annotated[
        int | None, Field(description="1 to 50. Without it: 1, or the old quantity in a swap.")
    ] = None,
    mode: Annotated[
        Literal["add", "set"],
        Field(description="'add' adds to what is there. 'set' makes it exactly this; 0 removes."),
    ] = "add",
    replaces_dish_id: Annotated[
        Id | None, Field(description="A dish in the cart that this one takes the place of.")
    ] = None,
    replace_cart: Annotated[
        bool,
        Field(description="Clears another restaurant's food. Only after the person says yes."),
    ] = False,
    avoid_allergens: Annotated[
        list[Allergy],
        Field(
            max_length=10,
            description=(
                "Allergies the person states now that may not be saved yet, such as 'peanut'. "
                "Only the person can remove one, on the website's cart page. Only peanut, tree "
                "nut, dairy, gluten, egg, soy and shellfish can be checked. Any other one is not "
                "saved and blocks nothing: tell the person what allergy_note says."
            ),
        ),
    ] = (),
) -> CartAnswer:
    """Adds one dish, changes its quantity, swaps it or removes it. Returns the whole cart.

    A dish that doesn't fit the person's food rules is refused, and nothing can change that.
    A cart holds food from one restaurant.
    """
    caller = current_caller()
    user_id = caller.user_id
    if avoid_allergens:
        # Saved on its own first: a refused dish must not make us forget the allergy.
        with transaction() as db:
            cart.remember_allergies(db, user_id, avoid_allergens, from_genie=caller.is_genie)
    with transaction() as db:
        answer = cart.add_to_cart(
            db, user_id, dish_id, quantity, mode, replaces_dish_id, replace_cart
        )
    _, others = sort_allergies(avoid_allergens)
    notes = [answer.allergy_note, *(reason.message for reason in not_covered(others))]
    answer.allergy_note = " ".join(note for note in notes if note) or None
    return answer


def view_cart() -> CartAnswer:
    """Shows the cart with today's prices. A dish that can't be ordered any more has reasons."""
    with transaction() as db:
        return cart.view_cart(db, current_caller().user_id)


def preview_order() -> PreviewAnswer:
    """Shows exactly what would be ordered, and returns a confirmation_id. It orders nothing.

    You must pass on every sentence in tell_the_customer to the customer, in that order and each
    on its own. When the total is above the saved budget, the budget note comes first. The budget,
    the total and the city are never the reason why an order is approved on the website.
    Then show the items, total, time, place and every note. deliver_to is a short name for the
    place; the approval page shows it with the full address.
    If approval.required is true, give them approval.url. Approving there places the order, so
    don't ask for a second yes; you can't approve for them. The id stops working after 10 minutes
    and after any change to the cart.
    """
    caller = current_caller()
    with transaction() as db:
        preview = previews.preview_order(db, caller.user_id, caller.mode)
        if caller.is_assistant:
            return for_an_assistant(preview, require_profile(db, caller.user_id).budget)
        return preview


def with_link[AnyOrder: OrderAnswer](order: AnyOrder, mode: ApprovalMode) -> AnyOrder:
    """Adds the order page's address. A test user can't log in, so a test token gets no link."""
    if mode == "human":
        order.order_url = orders.order_url(order.order_id)
    return order


def place_order(
    confirmation_id: Annotated[Id, Field(description="From preview_order.")],
) -> PlacedOrder:
    """Places the previewed order. Call it only after the person said yes to that preview.

    If they approved it on the website, it is already placed: call this without asking again,
    and it returns that order. The same confirmation_id never makes a second order.
    If the answer has an order_url, show it to the person as "Track your order".
    """
    caller = current_caller()
    with transaction() as db:
        order = orders.place_order(db, caller.user_id, confirmation_id, caller.mode)
        return with_link(order, caller.mode)


def track_order(
    order_id: Annotated[Id, Field(description="From place_order.")],
) -> OrderAnswer:
    """Shows where an order is now: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED
    or CANCELLED."""
    caller = current_caller()
    with transaction() as db:
        return with_link(orders.track_order(db, caller.user_id, order_id), caller.mode)


def cancel_order(
    order_id: Annotated[Id, Field(description="From place_order.")],
) -> OrderAnswer:
    """Cancels an order when the person asks. Only possible before the cooking starts."""
    caller = current_caller()
    with transaction() as db:
        return with_link(orders.cancel_order(db, caller.user_id, order_id), caller.mode)


READ_ONLY = (search_restaurants, get_menu, view_cart, track_order)
MAKES_CHANGES = (add_to_cart, preview_order, place_order, cancel_order)
