"""Stops tests from ever touching the development or live database."""

from sqlalchemy import URL

LOCAL_HOSTS = {"localhost", "127.0.0.1"}

# Written after "?" in an address, these replace the host or database we just checked.
REDIRECTING_OPTIONS = {"host", "hostaddr", "dbname", "service"}


def check_test_database(url: URL) -> None:
    """Raises an error unless the address is a local database whose name ends in _test."""
    is_local = url.host in LOCAL_HOSTS
    is_test = (url.database or "").endswith("_test")
    is_redirected = bool(REDIRECTING_OPTIONS & set(url.query))
    if not is_local or not is_test or is_redirected:
        raise RuntimeError(
            "the database must be on localhost and its name must end in _test, "
            f"not '{url.database}' on '{url.host}'."
        )
