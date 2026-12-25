"""Sign up, log in, log out."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.api.visitor import COOKIE_NAME, SessionToken, VisitorIp, check_origin
from app.db.session import transaction
from app.services import accounts, sessions

router = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])

# Only the shape is checked: something@something.something. We don't send emails.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=254, pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$"
    ),
]
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class EmailAndPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: Password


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
def sign_up(body: EmailAndPassword, response: Response, ip: VisitorIp) -> dict[str, str]:
    """Makes the account and logs in. The profile comes next, on its own page."""
    accounts.check_sign_up_limit(ip)
    with transaction() as db:
        user_id = accounts.create_user(db, body.email, body.password)
        token = sessions.start_session(db, user_id)
    set_cookie(response, token)
    return {"status": "ok"}


@router.post("/demo", status_code=201)
def start_demo(response: Response, ip: VisitorIp) -> dict[str, str]:
    """The "Try the demo" button."""
    accounts.check_demo_limit(ip)
    with transaction() as db:
        token = sessions.start_session(db, accounts.create_demo_user(db))
    set_cookie(response, token)
    return {"status": "ok"}


@router.post("/login")
def log_in(body: EmailAndPassword, response: Response, ip: VisitorIp) -> dict[str, str]:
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
