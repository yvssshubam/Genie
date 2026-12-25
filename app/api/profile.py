"""The logged-in person's food rules and delivery place."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.api.visitor import CurrentUserId, check_origin
from app.db.models import Profile, User
from app.db.session import transaction
from app.policy.food_rules import ALLERGENS, DIETS, WEBSITE_DIETS
from app.policy.location import CITY_POINTS
from app.services import chat, profiles
from app.services.sample_orders import add_sample_orders

router = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])

City = Literal[tuple(CITY_POINTS)]
# Postgres can't save the character \x00, so it is refused here. An empty address is allowed.
Address = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=300, pattern=r"^[^\x00]*$")
]
AllergyText = Annotated[str, StringConstraints(max_length=100, pattern=r"^[^\x00]*$")]


MAX_NAME_LENGTH = 50
# These two join letters in some Indian scripts, so a name may hold them.
JOINERS = "\u200c\u200d"


def clean_name(text: str) -> str:
    """One line of plain text. It is saved as typed, so "<b>" stays "<b>" and is never code."""
    name = " ".join(text.split())
    letters = "".join(letter for letter in name if letter not in JOINERS)
    if not letters or len(name) > MAX_NAME_LENGTH or not letters.isprintable():
        raise ValueError(f"must be 1 to {MAX_NAME_LENGTH} normal characters")
    return name


Name = Annotated[str, AfterValidator(clean_name)]


class NewName(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name


class FoodRules(NewName):
    diet: Literal[tuple(DIETS)]
    # Neither "no allergies" nor any allergy means that the question was skipped.
    no_allergies: bool = False
    allergies: list[AllergyText] = Field(default=[], max_length=30)
    budget: int | None = Field(default=None, ge=1, le=100_000, strict=True)


class NewPlace(BaseModel):
    """A change of place, and which point the distance is measured from.

    "keep" leaves the saved point as it is.
    """

    model_config = ConfigDict(extra="forbid")

    city: City
    address_text: Address = ""
    point: Literal["default", "device", "keep"]
    lat: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    lng: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)

    @model_validator(mode="after")
    def coordinates_belong_to_a_device_point(self) -> "NewPlace":
        needed = self.point == "device"
        if (self.lat is not None) != needed or (self.lng is not None) != needed:
            raise ValueError("lat and lng are needed for a device point, and only then")
        return self

    def checked_point(self) -> profiles.Point | None:
        if self.point == "device":
            return profiles.device_point(self.city, self.lat, self.lng)
        return profiles.city_centre(self.city) if self.point == "default" else None


class ChangedPlace(NewPlace):
    clear_cart: bool = Field(default=False, strict=True)  # the yes to "Clear it and switch?"


class Setup(FoodRules, NewPlace):
    """The page after sign-up. Only name, diet and city are required."""

    point: Literal["default", "device"] = "default"


class CurrentLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)


def show_profile(profile: Profile) -> dict:
    """What the website may see. The coordinates are left out: no page needs them."""
    is_default = profile.location_source == "default"
    return {
        "version": profile.version,
        "diet": profile.diet,
        "allergens": profile.allergens,  # null: the question was skipped
        "other_allergies": profile.other_allergies,
        "budget": profile.budget,
        "city": profile.city,
        "address_text": profile.address_text,
        "location_source": profile.location_source,
        "delivery_label": f"Home, {profile.city}",
        "delivery_note": (
            f"Delivery time is measured from the centre of {profile.city}." if is_default else None
        ),
    }


@router.get("/choices")
def choices() -> dict:
    """What the forms offer. Anyone may see it."""
    return {
        "cities": list(CITY_POINTS),
        "diets": [{"value": value, "label": label} for value, label in WEBSITE_DIETS.items()],
        "allergens": [{"value": value, "label": label} for value, label in ALLERGENS.items()],
    }


@router.get("/me")
def me(user_id: CurrentUserId) -> dict:
    """The profile is null until it is set up. The website then opens the setup page."""
    with transaction() as db:
        user = db.get_one(User, user_id)
        profile = profiles.find_profile(db, user_id)
        return {
            "email": user.email,  # null: someone who tries the demo
            "name": user.name,  # null: an account from before the name was asked
            "profile": show_profile(profile) if profile else None,
        }


@router.put("/profile/name")
def save_name(body: NewName, user_id: CurrentUserId) -> dict:
    """For an older account that has no name yet."""
    with transaction() as db:
        profiles.save_name(db, user_id, body.name)
    return {"name": body.name}


@router.post("/profile/nearest-city")
def find_nearest_city(body: CurrentLocation, user_id: CurrentUserId) -> dict:
    """Fills in the city on the setup page. A POST, so the coordinates are not in the address."""
    return {"city": profiles.city_near(body.lat, body.lng)}


@router.post("/profile/setup", status_code=201)
def set_up_profile(body: Setup, user_id: CurrentUserId) -> dict:
    values = body.model_dump(exclude={"name", "point", "lat", "lng"})
    new_point = body.checked_point()
    with transaction() as db:
        profile = profiles.set_up_profile(db, user_id, **values, point=new_point)
        profiles.save_name(db, user_id, body.name)
        if db.get_one(User, user_id).email is None:  # someone who tries the demo
            add_sample_orders(db, profile)
    return show_profile(profile)


@router.put("/profile/food-rules")
def save_food_rules(body: FoodRules, user_id: CurrentUserId) -> dict:
    with transaction() as db:
        profile = chat.save_food_rules(db, user_id, **body.model_dump(exclude={"name"}))
        profiles.save_name(db, user_id, body.name)
    return show_profile(profile)


@router.put("/profile/location")
def save_location(body: ChangedPlace, user_id: CurrentUserId) -> dict:
    new_point = body.checked_point()
    with transaction() as db:
        profile = profiles.save_location(
            db, user_id, body.city, body.address_text, new_point, body.clear_cart
        )
    return show_profile(profile)
