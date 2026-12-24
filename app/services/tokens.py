"""Tokens for /mcp: test tokens for the automated tests, personal keys for Claude or Cursor, and
a short one for each message to Genie.

The person gets a random token once. We keep only its hash, as with website logins.
"""

import secrets
from datetime import datetime, timedelta
from typing import Literal, NamedTuple
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import site_url
from app.db.models import ApiToken, User
from app.policy.approval import ApprovalMode
from app.policy.location import placeholder_address
from app.services.errors import AppError
from app.services.profiles import city_centre, set_up_profile
from app.services.rate_limits import count_try, hash_key
from app.services.sessions import hash_token

TokenKind = Literal["eval", "personal", "genie"]


class KindRules(NamedTuple):
    prefix: str
    lifetime: timedelta
    approval_mode: ApprovalMode  # what this token may do is fixed by its kind


KINDS: dict[TokenKind, KindRules] = {
    "eval": KindRules("twg_eval_", timedelta(days=7), "contract"),
    "personal": KindRules("twg_key_", timedelta(days=60), "human"),
    # Made for one chat message, used by our own server, and never sent to the browser.
    "genie": KindRules("twg_genie_", timedelta(minutes=5), "human"),
}
PREFIXES = tuple(rules.prefix for rules in KINDS.values())

TEST_TOKENS_PER_MINUTE = 60  # from one IP address
CALLS_PER_MINUTE = 120  # for one token
MAX_KEYS = 5  # for one person


class KeyInfo(BaseModel):
    id: str
    last_letters: str
    created_at: datetime
    expires_at: datetime


class KeyList(BaseModel):
    mcp_url: str
    keys: list[KeyInfo]


class NewKey(KeyList):
    key: str  # the only time it is ever shown


def create_token(db: Session, user_id: UUID, kind: TokenKind) -> str:
    rules = KINDS[kind]
    token = rules.prefix + secrets.token_urlsafe(32)
    db.add(
        ApiToken(
            token_hash=hash_token(token),
            user_id=user_id,
            kind=kind,
            last_letters=token[-4:],
            expires_at=func.now() + rules.lifetime,
        )
    )
    db.flush()
    return token


def find_token(db: Session, token: str) -> ApiToken | None:
    """The saved token, or None if it is unknown, cancelled or too old."""
    if not token.startswith(PREFIXES):
        return None
    return db.scalar(
        select(ApiToken).where(
            ApiToken.token_hash == hash_token(token), ApiToken.expires_at > func.now()
        )
    )


def end_token(db: Session, token: str) -> None:
    """The token stops working at once."""
    if row := find_token(db, token):
        db.delete(row)


def check_call_limit(token_id: str) -> None:
    count_try(hash_key("mcp", token_id), CALLS_PER_MINUTE, timedelta(minutes=1))


# Test tokens


def check_test_token_limit(ip: str) -> None:
    count_try(hash_key("eval-token", ip), TEST_TOKENS_PER_MINUTE, timedelta(minutes=1))


def create_test_token(
    db: Session, diet: str, allergens: list[str], city: str, budget: int | None
) -> str:
    """Makes a new user with this profile. Nobody can log in as this user."""
    user = User(email=None, password_hash=None)
    db.add(user)
    db.flush()
    set_up_profile(
        db,
        user.id,
        diet=diet,
        city=city,
        no_allergies=not allergens,
        allergies=allergens,
        budget=budget,
        address_text=placeholder_address(city),
        point=city_centre(city),
    )
    return create_token(db, user.id, "eval")


# Personal keys. Only for the person's own web page.


def list_keys(db: Session, user_id: UUID) -> KeyList:
    query = (
        select(ApiToken)
        .filter_by(user_id=user_id, kind="personal")
        .where(ApiToken.expires_at > func.now())
        .order_by(ApiToken.created_at.desc())
    )
    keys = [
        KeyInfo(
            id=str(row.id),
            last_letters=row.last_letters,
            created_at=row.created_at,
            expires_at=row.expires_at,
        )
        for row in db.scalars(query)
    ]
    return KeyList(mcp_url=f"{site_url()}/mcp", keys=keys)


def create_key(db: Session, user_id: UUID) -> NewKey:
    db.get_one(User, user_id, with_for_update=True)  # two requests at once can't pass the limit
    if len(list_keys(db, user_id).keys) >= MAX_KEYS:
        raise AppError(
            409, "TOO_MANY_KEYS", f"You can have {MAX_KEYS} keys. Cancel one you don't use first."
        )
    key = create_token(db, user_id, "personal")
    return NewKey(**list_keys(db, user_id).model_dump(), key=key)


def cancel_key(db: Session, user_id: UUID, key_id: UUID) -> KeyList:
    """The key stops working at once."""
    row = db.scalar(select(ApiToken).filter_by(id=key_id, user_id=user_id, kind="personal"))
    if row is None:
        raise AppError(404, "KEY_NOT_FOUND", "We can't find this key.")
    db.delete(row)
    db.flush()
    return list_keys(db, user_id)
