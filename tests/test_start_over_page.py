""" "Start over" on the page: where the button is, and what Genie says after it.

Node runs the real page of the menu, with a pretend React. The chats are real, and only the AI is a
fake.
"""

import json
import re
import subprocess

import pytest

from app.db.session import transaction
from app.services.cart import add_to_cart
from tests.helpers import FakeAI, open_chat, user_id_of
from tests.test_chat import DOSA, add
from tests.test_silent_status import PRETEND, SRC, WEB, needs_packages, run_pages
from tests.test_waiter import ask, look

pytestmark = pytest.mark.usefixtures("one_version")

ENGLISH = "Sure, what do you feel like now?"
HINGLISH = "Theek hai, ab kya khane ka mann hai?"
CART = {
    "english": f"{ENGLISH} Your cart is still here.",
    "hinglish": f"{HINGLISH} Aapka cart waise hi hai.",
}
HINTS = {"english": "Your cart stays as it is.", "hinglish": "Aapka cart waise hi rahega."}

# Is the button there? Then `act` (if there is one): what happens on the page.
LOOK = """
for (const { path, act } of given.pages) {
  location.pathname = path
  before = chat = given.before
  known = addUpdates(NO_UPDATES, [])
  await settle(4)
  const look = () => ({
    path: location.pathname, hasButton: Boolean(talkBox.props.onStartOver),
    hint: talkBox.props.startOverHint ?? null,
    line: talkBox.props.line, wishes: talkBox.props.wishes.map((one) => one.label),
  })
  const steps = [look()]
  if (act) {
    if (act === 'tap') talkBox.props.onStartOver()
    if (act === 'close') talkBox.props.onClose()
    if (act.say) talkBox.props.onSend(act.say, false)
    await settle(20)
    steps.push(look())
  }
  seen.push({ steps, ...voice() })
  close()
}
"""


def page_of(chat, tmp_path) -> dict:
    """What the page gets from our server now."""
    get = lambda path: chat.browser.get(path).json()  # noqa: E731
    return {
        "before": chat.page(),
        "first": get("/api/menu"),
        "cart": get("/api/cart"),
        "user": get("/api/me"),
        "choices": get("/api/choices"),
        "gnani": True,
        "pretend": PRETEND,
        "cache": (tmp_path / "vite").as_posix(),
        "stream": None,
    }


def look_at(given: dict, *paths: str, act=None) -> list[dict]:
    pages = [{"path": path, "act": act} for path in paths]
    return run_pages(given | {"pages": pages}, LOOK)


def has_button(given: dict, *paths: str) -> dict:
    seen = look_at(given, *paths)
    return {path: one["steps"][0]["hasButton"] for path, one in zip(paths, seen, strict=True)}


def fill_cart(chat) -> None:
    with transaction() as db:
        add_to_cart(db, user_id_of(chat.browser), DOSA, 2)


ALL = ("/", "/chat", "/cuisine/desserts", "/cart", "/orders/an-order")


@needs_packages
def test_the_button_is_only_where_genie_has_something(server, play, tmp_path):
    chat = open_chat(server)
    nothing = dict.fromkeys(ALL, False)
    assert has_button(page_of(chat, tmp_path), *ALL) == nothing

    ask(chat, play, "something spicy under 300", look(spice_min=3, max_price=300))
    given = page_of(chat, tmp_path)
    assert given["before"]["offered"] and given["before"]["wishes"]
    assert has_button(given, *ALL) == nothing | {"/chat": True}

    # Only words: Genie asks a question, and no dish is on the page
    chat = open_chat(server)
    ask(chat, play, "I'm hungry", look())
    assert chat.page()["offered"] == []
    given = page_of(chat, tmp_path)
    assert has_button(given, *ALL) == nothing | {"/chat": True}
    # When that answer is closed, the page is the first menu page again
    ((first, closed),) = [one["steps"] for one in look_at(given, "/chat", act="close")]
    assert (first["hasButton"], closed["hasButton"]) == (True, False)


@needs_packages
def test_the_list_keeps_its_button_when_the_words_are_closed(server, play, tmp_path):
    chat = open_chat(server)
    ask(chat, play, "something spicy", look(spice_min=3))
    (seen,) = look_at(page_of(chat, tmp_path), "/chat", act="close")
    assert [step["hasButton"] for step in seen["steps"]] == [True, True]


@needs_packages
def test_no_button_while_an_order_waits_for_its_yes(server, play, tmp_path):
    chat = open_chat(server)
    ask(chat, play, "the mysore masala dosa", [add(DOSA)])
    assert chat.last()["preview_id"]
    assert has_button(page_of(chat, tmp_path), "/", "/cart") == {"/": False, "/cart": False}


@needs_packages
@pytest.mark.parametrize("language", ["english", "hinglish"])
@pytest.mark.parametrize("has_cart", [True, False], ids=["cart", "empty cart"])
@pytest.mark.parametrize("way", ["tap", "typed"])
def test_genie_asks_again_and_the_first_page_opens(server, play, tmp_path, language, has_cart, way):
    chat = open_chat(server)
    if has_cart:
        fill_cart(chat)
    wish = {"english": "I want something spicy", "hinglish": "kuch teekha chahiye"}[language]
    ask(chat, play, wish, look(spice_min=3))
    given = page_of(chat, tmp_path)
    if way == "tap":
        fresh = chat.browser.post("/api/chat/new").json()
        given["others"] = {"/api/chat/new": fresh}
    else:
        ai = play(FakeAI())
        given["stream"] = chat.say("start over")
        given["after"] = chat.page()
        assert ai.requests == []
    (seen,) = look_at(given, "/chat", act="tap" if way == "tap" else {"say": "start over"})
    before, after = seen["steps"]
    assert before["hasButton"]
    plain = {"english": ENGLISH, "hinglish": HINGLISH}[language]
    line = CART[language] if has_cart else plain
    assert before["hint"] == (HINTS[language] if has_cart else None)
    after.pop("hint")  # nobody sees it without the button
    assert after == {"path": "/", "hasButton": False, "line": line, "wishes": []}
    assert seen["gnani"] == 0


@needs_packages
@pytest.mark.parametrize("path", ["/cart", "/orders/an-order", "/cuisine/desserts", "/"])
def test_the_words_open_the_first_page_from_everywhere(server, play, tmp_path, path):
    """There is no button on some of these pages, but the words work."""
    chat = open_chat(server)
    fill_cart(chat)
    given = page_of(chat, tmp_path)
    play(FakeAI())
    given |= {"stream": chat.say("start over"), "after": chat.page()}
    (seen,) = look_at(given, path, act={"say": "start over"})
    after = seen["steps"][-1]
    assert (after["path"], after["line"]) == ("/", CART["english"])


@needs_packages
def test_it_says_which_allergy_does_not_count_any_more(server, play, tmp_path):
    chat = open_chat(server, allergies=["soy"])
    ask(chat, play, "a snack, no peanuts", look(cuisine="Street Food"))
    given = page_of(chat, tmp_path)
    assert given["cart"]["avoid_allergens"] == ["peanut"]
    given["others"] = {"/api/chat/new": chat.browser.post("/api/chat/new").json()}
    given["cartAfter"] = chat.browser.get("/api/cart").json()
    (seen,) = look_at(given, "/chat", act="tap")
    assert seen["steps"][-1]["line"] == f"{ENGLISH} I don’t leave out peanut any more."


# The talk box as HTML, made with the real React
DRAW = """
import { createServer } from 'vite'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
let text = ''
for await (const part of process.stdin) text += part
const { cache, boxes } = JSON.parse(text)
const vite = await createServer({
  root: process.cwd(), configFile: false, logLevel: 'error', appType: 'custom', cacheDir: cache,
  optimizeDeps: { noDiscovery: true },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
})
const { default: TalkBox } = await vite.ssrLoadModule('/src/pieces/TalkBox.jsx')
const run = () => {}
const always = { words: '', onWords: run, onSend: run, onStartOver: run }
const pages = boxes.map((box) => (
  renderToStaticMarkup(createElement(TalkBox, { ...always, ...box }))
))
await vite.close()
console.log(JSON.stringify(pages))
process.exit(0)
"""


def draw(tmp_path, *boxes: dict) -> list[str]:
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", DRAW],
        input=json.dumps({"cache": (tmp_path / "vite").as_posix(), "boxes": boxes}),
        capture_output=True,
        cwd=WEB,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@needs_packages
def test_a_screen_reader_can_read_the_hint(tmp_path):
    """The button keeps its name, and the hint describes it, also while nobody can see the hint."""
    small = {"line": "Pick one", "startOverHint": HINTS["english"]}
    grown = small | {"question": "Which one?"}
    save = small | {"toSave": {"line": "You mentioned dairy. Save this?"}}
    for html in draw(tmp_path, small, grown, save):
        buttons = re.findall(r'<button[^>]*class="start-over .*?</button>', html)
        assert buttons
        ids = set()
        for button in buttons:
            assert 'aria-label="Start over"' in button
            assert "title=" not in button  # not the grey box of the browser
            (one,) = re.findall(r'aria-describedby="([^"]+)"', button)
            assert f'<span id="{one}" class="start-over-hint">{HINTS["english"]}</span>' in button
            ids.add(one)
        assert len(ids) == len(buttons)


@needs_packages
def test_no_hint_with_an_empty_cart(tmp_path):
    (html,) = draw(tmp_path, {"line": "Pick one"})
    assert "Start over" in html
    assert "start-over-hint" not in html
    assert "aria-describedby" not in html


def test_the_hint_shows_only_with_a_mouse_or_the_keyboard():
    css = (SRC / "site.css").read_text(encoding="utf-8")
    assert re.search(r"^\.start-over-hint \{ display: none;", css, re.M)
    laptop = "@media (min-width: 820px) and (hover: hover) {"
    assert css.count(laptop) == 1
    rules = css.split(laptop)[1].split("\n}")[0]
    assert ".start-over:enabled:is(:hover, :focus-visible) .start-over-hint" in rules
    assert "pointer-events: none" in rules
    assert css.count(".start-over-hint") == 1 + rules.count(".start-over-hint")


def test_no_page_says_new_chat_any_more():
    """Only what people read: text between tags, and words in quotes."""
    for file in [*SRC.rglob("*.js*")]:
        lines = file.read_text(encoding="utf-8").splitlines()
        for line in lines:
            code = re.sub(r"(^|\s)//.*", "", line)
            assert not re.search(r"\b(new|nayi) chat\b", code, re.I), f"{file.name}: {line}"
    page = (SRC / "browse" / "ThisChat.jsx").read_text(encoding="utf-8")
    assert re.search(r">\s*Start over\s*</button>", page)
