"""Keeps tests away from real databases, and asks before the live one is changed."""

from collections.abc import Callable

from sqlalchemy import URL

LOCAL_HOSTS = {"localhost", "127.0.0.1"}

# Written after "?" in an address, these replace the host or database we just checked.
REDIRECTING_OPTIONS = {"host", "hostaddr", "dbname", "service"}


def is_local(url: URL) -> bool:
    return url.host in LOCAL_HOSTS and not REDIRECTING_OPTIONS & set(url.query)


def check_test_database(url: URL) -> None:
    """Raises an error unless the address is a local database whose name ends in _test."""
    is_test = (url.database or "").endswith("_test")
    if not is_local(url) or not is_test:
        raise RuntimeError(
            "the database must be on localhost and its name must end in _test, "
            f"not '{url.database}' on '{url.host}'."
        )


def confirm_live_change(url: URL, ask: Callable[[str], str] = input) -> None:
    """Asks a person before a database that is not on this computer is changed.

    Shows only the host and the name, never the user or the password.
    """
    if is_local(url):
        return
    if "-pooler" in (url.host or ""):
        raise SystemExit("Use the direct address, the one without '-pooler'. Nothing was changed.")
    print(f"This changes the LIVE database '{url.database}' on {url.host}")
    if ask("Type yes to go on: ").strip() != "yes":
        raise SystemExit("Stopped. Nothing was changed.")
