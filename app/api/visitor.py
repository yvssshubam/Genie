"""Who is calling: their IP address, the site they come from, and the logged-in user."""

from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, Request

from app.config import allowed_origins, on_vercel
from app.db.session import transaction
from app.services.errors import AppError
from app.services.sessions import find_user_id

COOKIE_NAME = "twiggy_session"

SessionToken = Annotated[str | None, Cookie(alias=COOKIE_NAME)]


def visitor_ip(request: Request) -> str:
    """On Vercel every request comes through its proxy, which puts the real address in a header.

    Anywhere else a visitor could write that header, so it is ignored.
    """
    if on_vercel():
        address = request.headers.get("x-vercel-forwarded-for")
        if address:
            return address
    return request.client.host if request.client else "unknown"


VisitorIp = Annotated[str, Depends(visitor_ip)]


def check_origin(request: Request) -> None:
    """Refuses changes sent by another website. Browsers always send Origin with a change."""
    if request.method in ("GET", "HEAD"):
        return
    if request.headers.get("origin") not in allowed_origins():
        raise AppError(403, "WRONG_ORIGIN", "This request did not come from the Twiggy website.")


def current_user_id(token: SessionToken = None) -> UUID:
    """The person always comes from the cookie, never from the request body."""
    if token:
        with transaction() as db:
            user_id = find_user_id(db, token)
        if user_id:
            return user_id
    raise AppError(401, "NOT_LOGGED_IN", "Please log in.")


CurrentUserId = Annotated[UUID, Depends(current_user_id)]
