from app.main import app, healthz


def test_healthz_says_ok():
    assert healthz() == {"status": "ok"}


def test_healthz_keeps_its_exact_path():
    assert app.url_path_for("healthz") == "/healthz"
