"""Database tables."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, MetaData, String, func, true
from sqlalchemy.dialects.postgresql import ARRAY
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
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(unique=True)  # saved in small letters
    password_hash: Mapped[str]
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
    # NULL means the question was skipped. An empty list means "I have no allergies".
    allergens: Mapped[list[str] | None] = mapped_column(ARRAY(String))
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


class LoginSession(Base):
    """One logged-in browser. Named so it is not confused with SQLAlchemy's Session."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class RateLimit(Base):
    """How often something was tried since window_start."""

    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(primary_key=True)  # a hash, never an email or IP address
    window_start: Mapped[datetime]
    count: Mapped[int]
