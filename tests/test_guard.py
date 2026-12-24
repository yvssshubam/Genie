import pytest
from sqlalchemy import make_url

from app.db.guard import check_test_database, confirm_live_change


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


LIVE = "postgresql://owner:pw@ep-example.ap-southeast-1.aws.neon.tech/twiggy?sslmode=require"


def test_a_local_database_is_changed_without_a_question():
    def ask(question):
        raise AssertionError("nobody should be asked")

    confirm_live_change(make_url("postgresql+psycopg://user:pw@localhost:5432/twiggy_dev"), ask)


def test_a_live_database_is_changed_only_after_yes(capsys):
    confirm_live_change(make_url(LIVE), lambda question: "yes")
    shown = capsys.readouterr().out
    assert "ep-example.ap-southeast-1.aws.neon.tech" in shown
    assert "pw" not in shown


@pytest.mark.parametrize("answer", ["", "y", "no", "Yes please"])
def test_any_other_answer_stops(answer):
    with pytest.raises(SystemExit, match="Nothing was changed"):
        confirm_live_change(make_url(LIVE), lambda question: answer)


def test_a_redirected_local_address_counts_as_live():
    url = make_url("postgresql+psycopg://user:pw@localhost:5432/twiggy_dev?host=db.example.com")
    with pytest.raises(SystemExit):
        confirm_live_change(url, lambda question: "no")


def test_the_pooled_address_is_refused():
    """Table changes need Neon's direct address."""
    url = make_url(LIVE.replace("ep-example.", "ep-example-pooler."))
    with pytest.raises(SystemExit, match="direct address"):
        confirm_live_change(url, lambda question: "yes")
