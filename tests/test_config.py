import pytest

from app import config


@pytest.fixture
def no_address(monkeypatch):
    """Removes DATABASE_URL for one test. monkeypatch puts the old value back afterwards."""
    monkeypatch.setenv("DATABASE_URL", "placeholder")
    monkeypatch.delenv("DATABASE_URL")


def test_value_comes_from_the_env_file(tmp_path, no_address):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=from-file\n")
    config.load_env_file(env_file)
    assert config.database_url() == "from-file"


def test_env_file_never_replaces_a_value_that_is_already_set(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "already-set")
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=from-file\n")
    config.load_env_file(env_file)
    assert config.database_url() == "already-set"


def test_missing_env_file_is_fine(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "given-by-the-host")
    config.load_env_file(tmp_path / ".env")
    assert config.database_url() == "given-by-the-host"


def test_missing_address_gives_a_clear_error(no_address):
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        config.database_url()


def test_allowed_hosts_include_our_address_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "main.example")
    monkeypatch.setenv("VERCEL_URL", "one-deployment.example")
    hosts = config.allowed_hosts()
    assert "main.example" in hosts
    assert "one-deployment.example" in hosts


def test_on_vercel_only_our_own_address_may_send_changes(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "main.example")
    monkeypatch.setenv("VERCEL_URL", "one-deployment.example")
    assert config.allowed_origins() == ["https://main.example", "https://one-deployment.example"]


def test_allowed_hosts_on_this_computer_are_only_local(monkeypatch):
    monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL", raising=False)
    monkeypatch.delenv("VERCEL_URL", raising=False)
    assert all(host.startswith(("localhost", "127.0.0.1")) for host in config.allowed_hosts())
