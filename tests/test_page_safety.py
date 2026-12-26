"""The safety headers of the website, and that all text is shown only as text."""

import base64
import hashlib
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WEB = ROOT / "web"
BUILT = WEB / "dist" / "index.html"


def headers_for(path: str) -> dict:
    """As Vercel does it: every rule whose source fits the whole path."""
    rules = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))["headers"]
    return {
        one["key"]: one["value"]
        for rule in rules
        if re.fullmatch(rule["source"], path)
        for one in rule["headers"]
    }


@pytest.mark.parametrize("path", ["/", "/chat", "/approve/some-id", "/api/me", "/assets/a.js"])
def test_the_headers_of_every_page(path):
    headers = headers_for(path)
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"  # nobody can put our Confirm button in their page
    assert headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert headers["Referrer-Policy"] == "same-origin"  # approval links stay with us
    assert "microphone=(self)" in headers["Permissions-Policy"]
    assert "geolocation=(self)" in headers["Permissions-Policy"]


def test_the_mcp_answers_stay_as_they_are():
    assert headers_for("/mcp") == {}


def test_files_that_never_change_are_still_kept():
    assert "immutable" in headers_for("/assets/index-1.js")["Cache-Control"]


def test_no_code_of_the_website_writes_html():
    unsafe = re.compile(
        r"dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write|eval\("
    )
    files = [one for one in (WEB / "src").rglob("*") if one.suffix in (".js", ".jsx")]
    assert len(files) > 50
    assert [one.name for one in files if unsafe.search(one.read_text(encoding="utf-8"))] == []


def test_the_page_has_no_handler_that_the_rules_would_stop():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert re.findall(r"\son[a-z]+=\"", page) == []


@pytest.mark.skipif(not BUILT.exists(), reason="the website is not built here")
def test_the_built_page_allows_only_its_own_script():
    page = BUILT.read_text(encoding="utf-8")
    rules = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)[1]
    scripts = re.findall(r"<script>(.*?)</script>", page, re.DOTALL)
    assert len(scripts) == 1
    digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
    assert f"script-src 'self' 'sha256-{digest}';" in rules
    assert "media-src 'self' blob:" in rules  # Genie's voice comes as a file from our server
    assert "'unsafe-eval'" not in rules
    assert page.index("http-equiv") < page.index("<script>")  # it counts only for what comes after
