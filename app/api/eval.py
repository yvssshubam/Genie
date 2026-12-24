"""Test tokens for the automated tests: a new user with the profile that was sent."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.profile import AllergyText, City
from app.api.visitor import VisitorIp
from app.db.session import transaction
from app.policy.food_rules import DIETS
from app.services import tokens

# No check_origin here: scripts call this, and it uses no cookie.
router = APIRouter(prefix="/api/eval")


class TestProfile(BaseModel):
    """Extra fields are ignored, so a test script that sends more still gets its token."""

    diet: Literal[tuple(DIETS)]
    allergens: list[AllergyText] = Field(default=[], max_length=30)
    city: City
    budget: int | None = Field(default=None, ge=1, le=100_000)


class TestToken(BaseModel):
    token: str


@router.post("/token")
def make_test_token(body: TestProfile, ip: VisitorIp) -> TestToken:
    tokens.check_test_token_limit(ip)
    with transaction() as db:
        return TestToken(token=tokens.create_test_token(db, **body.model_dump()))
