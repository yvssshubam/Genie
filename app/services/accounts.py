"""Sign up and log in with an email and a password."""

from datetime import timedelta
from functools import lru_cache
from uuid import UUID

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import transaction
from app.services.errors import AppError, TooManyTries
from app.services.rate_limits import count_try, hash_key, reset_count

SIGN_UPS_PER_MINUTE = 60  # from one IP address
LOGINS_PER_MINUTE = 60  # from one IP address
WRONG_PASSWORDS = 5  # for one email from one IP address
WRONG_PASSWORDS_WINDOW = timedelta(minutes=15)
DEMOS_PER_DAY = 5  # from one IP address
MIN_PASSWORD_LENGTH = 8  # only for a new account: login never checks it

password_hash = PasswordHash.recommended()  # Argon2


@lru_cache
def unused_hash() -> str:
    """Checked when the email is unknown, so that answer takes as long as a wrong password."""
    return password_hash.hash("no user has this password")


def clean_email(email: str) -> str:
    return email.strip().lower()


def check_sign_up_limit(ip: str) -> None:
    count_try(hash_key("signup", ip), SIGN_UPS_PER_MINUTE, timedelta(minutes=1))


def create_user(db: Session, email: str, password: str) -> UUID:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            422,
            "PASSWORD_TOO_SHORT",
            f"Please choose a password with at least {MIN_PASSWORD_LENGTH} characters.",
        )
    user = User(email=clean_email(email), password_hash=password_hash.hash(password))
    db.add(user)
    try:
        db.flush()  # sends it now, so the database can refuse an email that is already used
    except IntegrityError:
        raise AppError(
            409, "EMAIL_TAKEN", "This email already has an account. Please log in."
        ) from None
    return user.id


def check_demo_limit(ip: str) -> None:
    try:
        count_try(hash_key("demo", ip), DEMOS_PER_DAY, timedelta(days=1))
    except TooManyTries as error:
        error.message = "The demo was opened many times from here today. Please sign up instead."
        raise


def create_demo_user(db: Session) -> UUID:
    """A new person for each tap on "Try the demo", so nobody shares a cart. There is no email and
    no password: the cookie of this browser is the only way in. The food rules come next, on the
    setup page, like for everybody else."""
    user = User(email=None, password_hash=None, name="Guest")
    db.add(user)
    db.flush()
    return user.id


def check_login(email: str, password: str, ip: str) -> UUID:
    """Returns the user's id, or raises the same error for a wrong email and a wrong password."""
    email = clean_email(email)
    count_try(hash_key("login", ip), LOGINS_PER_MINUTE, timedelta(minutes=1))

    # Counted before the password is checked. Counting afterwards would let many tries sent
    # at the same moment all get through. The right password sets the count back to 0.
    wrong_password_key = hash_key("wrong-password", email, ip)
    count_try(wrong_password_key, WRONG_PASSWORDS, WRONG_PASSWORDS_WINDOW)

    with transaction() as db:
        user = db.scalar(select(User).where(User.email == email))
    is_right = password_hash.verify(password, user.password_hash if user else unused_hash())
    if user is None or not is_right:
        raise AppError(401, "WRONG_LOGIN", "The email or the password is wrong.")

    reset_count(wrong_password_key)
    return user.id
