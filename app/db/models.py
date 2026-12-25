"""Database tables."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    MetaData,
    String,
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    # Fixed name patterns, so later migrations can find a constraint by its name.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(primary_key=True)  # R001 to R120
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    # Untrusted text, and some of it holds hidden instructions. Never send it to a tool or an AI.
    description: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]  # only for showing; is_open decides
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="veg_type"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_level"),
        CheckConstraint("price > 0", name="price"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)  # D0001 to D3000
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]  # can repeat inside one restaurant, so always use the id
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(String))
    price: Mapped[int]  # whole rupees
    prep_minutes: Mapped[int]
    rating: Mapped[float]
    available: Mapped[bool] = mapped_column(server_default=true())  # ours, not in the dataset


class User(Base):
    """A person with an email and a password, or a test or demo user with neither."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("(email IS NULL) = (password_hash IS NULL)", name="login"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str | None] = mapped_column(unique=True)  # saved in small letters
    password_hash: Mapped[str | None]
    name: Mapped[str | None]  # plain text the person typed. Private: never for an AI or a log
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Profile(Base):
    """One person's food rules and delivery place."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'eggetarian', 'jain', 'nonveg')", name="diet"),
        CheckConstraint("budget > 0", name="budget"),
        CheckConstraint("location_source IN ('default', 'device')", name="location_source"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    version: Mapped[int] = mapped_column(server_default="1")  # goes up on every change

    # The row is made by "Set up your profile". Only accounts from before that page have no diet.
    diet: Mapped[str | None]
    # NULL means the question was skipped. An empty list means "No allergies".
    allergens: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    # Not used any more: only the seven allergens are saved.
    other_allergies: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")
    budget: Mapped[int | None]  # whole rupees for one order

    # Private: never log these or send them to an AI.
    city: Mapped[str]
    address_text: Mapped[str | None]  # only for showing; never turned into coordinates
    lat: Mapped[float]
    lng: Mapped[float]
    location_source: Mapped[str]  # "default" is the middle of the city


class Cart(Base):
    """One person's cart. The row stays when it is empty, so the version never starts again."""

    __tablename__ = "carts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    version: Mapped[int] = mapped_column(server_default="1")  # goes up on every change
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))  # NULL: empty
    # Allergies said in the chat. They are added to the profile's own, never used instead of them.
    avoid_allergens: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")


class CartItem(Base):
    """One dish in a cart. The price is not saved here: it always comes from the dish."""

    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity"),)

    cart_id: Mapped[UUID] = mapped_column(ForeignKey("carts.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Preview(Base):
    """An exact copy of an order that was shown and not placed yet. Its id is the confirmation id.

    A row is never changed, except to say which preview came in its place.
    """

    __tablename__ = "previews"
    __table_args__ = (
        CheckConstraint("(question IS NULL) = (address_text IS NOT NULL)", name="question"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    cart_id: Mapped[UUID] = mapped_column(ForeignKey("carts.id"))
    # Any change to the cart, the food rules or the place raises a version. Then this is refused.
    cart_version: Mapped[int]
    profile_version: Mapped[int]
    # Copies, with no link to the menu: a menu may change later.
    restaurant_id: Mapped[str]
    restaurant_name: Mapped[str]
    city: Mapped[str]  # of the restaurant, and so of the delivery
    items: Mapped[list[dict]] = mapped_column(JSONB)
    total: Mapped[int]  # whole rupees
    prep_minutes: Mapped[int]  # cooking time of the slowest dish
    eta_minutes: Mapped[int]  # cooking and the trip
    notes: Mapped[list[str]] = mapped_column(ARRAY(String))
    approval_reasons: Mapped[list[str]] = mapped_column(ARRAY(String))
    # Private: never log it or send it to an AI. NULL: the question must be answered first.
    address_text: Mapped[str | None]
    deliver_to: Mapped[str]  # a label without the address, such as "Home, Pune"
    question: Mapped[str | None]
    replaced_by: Mapped[UUID | None] = mapped_column(ForeignKey("previews.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class Approval(Base):
    """A person's yes to one preview. Only our website writes it, never a tool or an AI."""

    __tablename__ = "approvals"
    __table_args__ = (CheckConstraint("method IN ('page', 'button', 'typed')", name="method"),)

    preview_id: Mapped[UUID] = mapped_column(ForeignKey("previews.id"), primary_key=True)
    amount: Mapped[int]
    reasons: Mapped[list[str]] = mapped_column(ARRAY(String))  # what the person was warned about
    method: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Order(Base):
    """A placed order. It keeps its own copy of everything, so nothing can change it later."""

    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # Unique: the last guard against a double order. One preview can make one order.
    preview_id: Mapped[UUID] = mapped_column(ForeignKey("previews.id"), unique=True)
    restaurant_id: Mapped[str]
    restaurant_name: Mapped[str]
    city: Mapped[str]
    total: Mapped[int]
    prep_minutes: Mapped[int]  # cooking time of the slowest dish
    eta_minutes: Mapped[int]  # cooking and the trip
    address_text: Mapped[str]  # private, as in the preview
    deliver_to: Mapped[str]
    placed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    cancelled_at: Mapped[datetime | None]  # every other status comes from the time


class OrderItem(Base):
    """One dish of an order, as it was when the order was placed."""

    __tablename__ = "order_items"

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)  # the order of the lines: 0, 1, 2
    dish_id: Mapped[str]
    name: Mapped[str]
    price: Mapped[int]
    quantity: Mapped[int]


class Conversation(Base):
    """One chat with Genie. The newest one of a person is the one on their screen."""

    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    state: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # a ChatState
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ChatMessage(Base):
    """One message, as the person sees it. The AI gets only the text of the last few."""

    __tablename__ = "messages"
    __table_args__ = (
        # "order": our own code says that an order was placed. An AI never writes one.
        CheckConstraint("role IN ('user', 'genie', 'order')", name="role"),
        CheckConstraint("(role = 'order') = (order_id IS NOT NULL)", name="order"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)  # also the order of the chat
    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str]
    text: Mapped[str]
    steps: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")
    # The preview that this message shows. A yes counts only for the preview in the last message.
    preview_id: Mapped[UUID | None] = mapped_column(ForeignKey("previews.id"), index=True)
    # This message named the exact amount of an expensive order and asked once more.
    asks_again: Mapped[bool] = mapped_column(server_default=false())
    # Unique: the message about an order appears once.
    order_id: Mapped[UUID | None] = mapped_column(ForeignKey("orders.id"), unique=True)
    ai_model: Mapped[str | None]  # which AI wrote it. NULL: our own code
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LoginSession(Base):
    """One logged-in browser. Named so it is not confused with SQLAlchemy's Session."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class ApiToken(Base):
    """A token for /mcp. It belongs to one person, and we keep only its hash."""

    __tablename__ = "api_tokens"
    __table_args__ = (CheckConstraint("kind IN ('eval', 'personal', 'genie')", name="kind"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # Set when the token is made, and never changed. It decides if a person must approve orders.
    kind: Mapped[str]
    last_letters: Mapped[str]  # so a person can tell two keys apart
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class ScopeEvent(Base):
    """A message that was not about food, or a sentence of the AI that we replaced."""

    __tablename__ = "scope_events"
    __table_args__ = (CheckConstraint("action IN ('declined', 'cut', 'replaced')", name="action"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str]  # such as "coding", "role" or "promise"
    action: Mapped[str]
    text: Mapped[str]  # the start of the person's message. Private: never shown or logged
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class RateLimit(Base):
    """How often something was tried since window_start."""

    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(primary_key=True)  # a hash, never an email or IP address
    window_start: Mapped[datetime]
    count: Mapped[int]
