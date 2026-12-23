"""Website logins. The browser holds a random token; we keep only its hash."""

import hashlib
import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models import LoginSession

SESSION_LIFETIME = timedelta(days=7)


def hash_token(token: str) -> str:
    """A fast hash is enough here: the token is long and random, unlike a password."""
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user_id: UUID) -> str:
    """Saves a new session and returns the token for the cookie."""
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=hash_token(token),
            user_id=user_id,
            expires_at=func.now() + SESSION_LIFETIME,
        )
    )
    return token


def find_user_id(db: Session, token: str) -> UUID | None:
    """The user this token belongs to, or None if it is unknown or too old."""
    return db.scalar(
        select(LoginSession.user_id).where(
            LoginSession.token_hash == hash_token(token),
            LoginSession.expires_at > func.now(),
        )
    )


def end_session(db: Session, token: str) -> None:
    db.execute(delete(LoginSession).where(LoginSession.token_hash == hash_token(token)))
