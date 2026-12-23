"""Sign up, log in, log out."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.api.profile import Place
from app.api.visitor import COOKIE_NAME, SessionToken, VisitorIp, check_origin
from app.db.session import transaction
from app.services import accounts, profiles, sessions

router = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])

# Only the shape is checked: something@something.something. We don't send emails.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=254, pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$"
    ),
]
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: Password


class SignUp(Login, Place):
    """An account always starts with a city and an address."""


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(sessions.SESSION_LIFETIME.total_seconds()),
        httponly=True,  # scripts on the page can't read it
        secure=True,
        samesite="lax",
    )


@router.post("/signup", status_code=201)
def sign_up(body: SignUp, response: Response, ip: VisitorIp) -> dict[str, str]:
    accounts.check_sign_up_limit(ip)
    point = body.checked_point()  # first, so a wrong place never leaves a half-made account
    with transaction() as db:
        user_id = accounts.create_user(db, body.email, body.password)
        profiles.create_profile(db, user_id, body.city, body.address_text, point)
        token = sessions.start_session(db, user_id)
    set_cookie(response, token)
    return {"status": "ok"}


@router.post("/login")
def log_in(body: Login, response: Response, ip: VisitorIp) -> dict[str, str]:
    user_id = accounts.check_login(body.email, body.password, ip)
    with transaction() as db:
        token = sessions.start_session(db, user_id)
    set_cookie(response, token)
    return {"status": "ok"}


@router.post("/logout", status_code=204)
def log_out(response: Response, token: SessionToken = None) -> None:
    if token:
        with transaction() as db:
            sessions.end_session(db, token)
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=True, samesite="lax")
