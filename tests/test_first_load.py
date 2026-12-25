"""The fast start of the website. index.html asks the server before the code of the page is here,
and shows the closed menu. The code under test is JavaScript, so node runs it."""

import json
import subprocess
from pathlib import Path

WEB = Path(__file__).parent.parent / "web"
START = """
globalThis.window = globalThis
const { callServer, within } = await import('./api.js')
const asked = []
globalThis.fetch = async (path, { method } = {}) => {
  asked.push(`${method} ${path}`)
  return Response.json({ from: 'server' })
}
window.early = {}
for (const path of ['/api/me', '/api/menu']) {
  window.early[path] = Promise.resolve(Response.json({ from: 'early' }))
}
"""


def run(code: str) -> list:
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", START + code],
        cwd=WEB / "src",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_an_early_answer_is_used_once():
    first, second, asked = run("""
const first = await callServer('GET', '/api/me')
const second = await callServer('GET', '/api/me')
console.log(JSON.stringify([first.from, second.from, asked]))
""")
    assert (first, second, asked) == ("early", "server", ["GET /api/me"])


def test_no_early_answer_is_used_after_a_change():
    """Someone else may have logged in, or the food rules are new."""
    answers = run("""
await callServer('POST', '/api/login', {})
console.log(JSON.stringify([(await callServer('GET', '/api/menu')).from]))
""")
    assert answers == ["server"]


def test_an_early_answer_that_failed_is_a_problem_with_a_message():
    problem, again = run("""
window.early['/api/menu'] = Promise.reject(new TypeError('Failed to fetch'))
const problem = await callServer('GET', '/api/menu').catch((error) => error)
const again = await callServer('GET', '/api/menu')  // "Try again"
console.log(JSON.stringify([problem, again.from]))
""")
    assert problem["code"] == "NO_CONNECTION" and problem["message"]
    assert again == "server"


def test_try_again_never_takes_another_early_failure():
    """Without a connection all of them fail, and each one would spoil one more try."""
    answers = run("""
const broken = () => Promise.reject(new TypeError('Failed to fetch'))
window.early = { '/api/me': broken(), '/api/menu': broken() }
window.early['/api/menu'].catch(() => {})
await callServer('GET', '/api/me').catch(() => {})
console.log(JSON.stringify([(await callServer('GET', '/api/menu')).from]))
""")
    assert answers == ["server"]


def test_the_first_page_does_not_wait_forever():
    problem, value = run("""
const problem = await within(20, new Promise(() => {})).catch((error) => error)
const value = await within(20, Promise.resolve('here'))
console.log(JSON.stringify([problem, value]))
""")
    assert (problem["code"], value) == ("NO_CONNECTION", "here")


def test_the_closed_menu_in_the_page_is_the_same_as_in_the_code():
    """React takes its place, and nobody should see that."""
    page = (WEB / "index.html").read_text(encoding="utf-8")
    code = "".join(
        (WEB / "src" / "pieces" / name).read_text(encoding="utf-8")
        for name in ("Cover.jsx", "Table.jsx")
    )
    for same in (
        "/dishes/cover.webp",
        "/table/table-phone-light.webp",
        "/table/table-wide-light.webp",
        "Here comes your menu.",
        "(max-width: 819px)",
    ):
        assert same in page and same in code, same
        if same.startswith("/"):
            assert (WEB / "public" / same[1:]).is_file()
