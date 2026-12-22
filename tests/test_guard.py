import pytest
from sqlalchemy import make_url

from app.db.guard import check_test_database


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1"])
def test_local_test_database_is_allowed(host):
    check_test_database(make_url(f"postgresql+psycopg://user:pw@{host}:5432/twiggy_test"))


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://user:pw@localhost:5432/twiggy_dev",
        "postgresql+psycopg://user:pw@db.example.com:5432/twiggy_test",
        "postgresql+psycopg://user:pw@localhost.example.com:5432/twiggy_test",
        "postgresql+psycopg://user:pw@localhost:5432/test_twiggy",
        "postgresql+psycopg://user:pw@localhost:5432",
        # These options would quietly send the connection somewhere else.
        "postgresql+psycopg://user:pw@localhost:5432/twiggy_test?host=db.example.com",
        "postgresql+psycopg://user:pw@localhost:5432/twiggy_test?dbname=twiggy_dev",
    ],
)
def test_any_other_database_is_refused(url):
    with pytest.raises(RuntimeError) as error:
        check_test_database(make_url(url))
    assert "pw" not in str(error.value)
