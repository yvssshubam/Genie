"""The weather offer in the green box. Node runs the real page of the menu, with a pretend React.
The answers of our server are made up here, so no weather service is ever asked."""

import re

import pytest

from tests.helpers import open_chat
from tests.test_silent_status import SRC, needs_packages, run_pages, with_status
from tests.test_start_over_page import draw, page_of

RAIN = {"reason": "rain", "city": "Mumbai", "degrees": 24, "wish": "Something spicy"}
COLD = {"reason": "cold", "city": "Delhi", "degrees": 12, "wish": "Something spicy"}
HOT = {"reason": "hot", "city": "Pune", "degrees": 36, "wish": "Something mild"}

# One page after the other. `weather`: the answer, or "broken" or "never". `acts`: what happens.
LOOK = """
const { default: OpenMenu } = await vite.ssrLoadModule('/src/pieces/OpenMenu.jsx')
const real = globalThis.fetch
let questions
let sent
let release
globalThis.fetch = async (path, options) => {
  if (path === '/api/chat' && options.method === 'POST') sent.push(JSON.parse(options.body))
  if (path !== '/api/menu/weather') return real(path, options)
  questions += 1
  const { weather } = now
  if (weather === 'never') return new Promise(() => {})
  if (weather === 'broken') return json({ code: 'SERVER_ERROR', message: 'Oh no' }, 500)
  if (now.isSlow) await new Promise((done) => (release = done))
  return json(weather)
}
let now
for (now of given.pages) {
  questions = 0
  sent = []
  const store = {}
  const storage = {
    getItem: (key) => store[key] ?? null,
    setItem: (key, value) => { store[key] = value },
    removeItem: (key) => { delete store[key] },
  }
  Object.defineProperty(globalThis, 'sessionStorage', { value: storage, configurable: true })
  globalThis.matchMedia = () => (
    { matches: !now.isPhone, addEventListener() {}, removeEventListener() {} }
  )
  location.pathname = now.path ?? '/'
  before = chat = { ...given.before, language: now.language ?? 'english', ai_state: 'ready' }
  known = addUpdates(NO_UPDATES, now.orders ?? [])
  const look = () => {
    const { offer, line } = talkBox.props
    const shown = offer ? { line: offer.line, button: offer.button } : null
    return { offer: shown, line, path: location.pathname, questions }
  }
  await settle(4)
  const steps = [look()]
  for (const act of now.acts ?? []) {
    if (act === 'release') release()
    if (act === 'tap') talkBox.props.offer.onTake()
    if (act === 'type') talkBox.props.onSend('hello', false)
    if (act === 'suggestion') talkBox.props.onSend('Under ₹300', true)
    if (act === 'order') known = addUpdates(known, given.orders)
    if (act.go) location.pathname = act.go
    if (act === 'reopen') close()
    if (act === 'turn') {
      const page = show(MenuSide, props())
      page.props.children.flat().find((one) => one?.type === OpenMenu).props.left.props.onNext()
    }
    await settle(20)
    steps.push(look())
  }
  seen.push({ steps, sent, ...voice() })
  close()
}
"""


@pytest.fixture
def given(server, tmp_path) -> dict:
    chat = open_chat(server)
    page = page_of(chat, tmp_path)
    return page | {"after": chat.page(), "stream": "data: [DONE]\n\n"}


def see(given: dict, *pages: dict) -> list[dict]:
    return run_pages(given | {"pages": pages}, LOOK)


def offers(one: dict) -> list[bool]:
    return [step["offer"] is not None for step in one["steps"]]


LINES = [
    (RAIN, "english", "It’s raining in Mumbai. Something spicy?", "Find something spicy"),
    (COLD, "english", "It’s 12° in Delhi. Something spicy?", "Find something spicy"),
    (HOT, "english", "It’s 36° in Pune. Something mild?", "Find something mild"),
    (RAIN, "hinglish", "Mumbai mein baarish ho rahi hai. Kuch teekha?", "Kuch teekha dikhao"),
    (COLD, "hinglish", "Delhi mein 12° hai. Kuch teekha?", "Kuch teekha dikhao"),
    (HOT, "hinglish", "Pune mein 36° hai. Kuch kam teekha?", "Kuch kam teekha dikhao"),
]


@needs_packages
def test_the_words_of_each_offer(given):
    seen = see(given, *[{"weather": one, "language": language} for one, language, *_ in LINES])
    for (_, _, line, button), one in zip(LINES, seen, strict=True):
        assert one["steps"][-1]["offer"] == {"line": line, "button": button}
        assert (one["said"], one["sent"]) == ([], [])  # it is not read aloud, and sends nothing


@needs_packages
def test_the_page_comes_first_and_the_offer_after_it(given):
    (one,) = see(given, {"weather": RAIN, "isSlow": True, "acts": ["release"]})
    assert offers(one) == [False, True]
    first, then = one["steps"]
    assert first["line"] == then["line"] == "What do you feel like eating?"


@needs_packages
@pytest.mark.parametrize("weather", [None, "broken", "never"])
def test_no_weather_is_no_offer_and_no_error(given, weather):
    (one,) = see(given, {"weather": weather})
    (step,) = one["steps"]
    assert (step["offer"], step["line"]) == (None, "What do you feel like eating?")


@needs_packages
def test_a_tap_sends_the_same_words_as_typing(given):
    for offer in (RAIN, HOT):
        for language in ("english", "hinglish"):
            page = {"weather": offer, "language": language, "acts": ["tap", {"go": "/"}, "reopen"]}
            (one,) = see(given, page)
            assert [(sent["text"], sent["how"]) for sent in one["sent"]] == [
                (offer["wish"], "tapped")
            ]
            assert offers(one) == [True, False, False, False]


@needs_packages
@pytest.mark.parametrize("act", ["type", "suggestion"])
def test_any_message_ends_the_offer(given, act):
    """Also when the person comes back to the first page, or opens the menu again."""
    (one,) = see(given, {"weather": RAIN, "acts": [act, {"go": "/"}, "reopen"]})
    assert offers(one) == [True, False, False, False]


@needs_packages
def test_only_on_the_first_menu_page(given):
    paths = ("/chat", "/cuisine/desserts", "/cart", "/orders/an-order")
    for path, one in zip(
        paths, see(given, *[{"weather": RAIN, "path": p} for p in paths]), strict=True
    ):
        assert offers(one) == [False], path
        assert one["steps"][0]["questions"] == 0, path
    (one,) = see(given, {"weather": RAIN, "acts": [{"go": "/cuisine/desserts"}, {"go": "/"}]})
    assert offers(one) == [True, False, True]


@needs_packages
def test_not_on_the_second_page_of_a_phone(given):
    (one,) = see(given, {"weather": RAIN, "isPhone": True, "acts": ["turn"]})
    assert offers(one) == [True, False]


@needs_packages
def test_never_while_an_order_is_active(given):
    order = {"order_id": "an-order", "placed_at": "2026-12-27T10:00:00Z", "eta_minutes": 30}
    order |= {"name": "Masala Dosa", "restaurant_name": "Chaat Hub 1", "restaurant": "Chaat Hub 1"}
    active = [with_status(order, "PLACED", "english")]
    done = [with_status(order, "DELIVERED", "english")]
    pages = [
        {"weather": RAIN, "orders": active},
        {"weather": RAIN, "orders": done},
        {"weather": RAIN, "acts": ["order"]},
    ]
    on_its_way, delivered, new = see(given | {"orders": active}, *pages)
    assert offers(on_its_way) == [False]
    assert on_its_way["steps"][0]["questions"] == 0
    assert offers(delivered) == [True]
    assert offers(new) == [True, False]


OFFER = {"line": "It’s raining in Mumbai. Something spicy?", "button": "Find something spicy"}


@needs_packages
def test_one_line_one_button_and_the_credit_link(tmp_path):
    (html,) = draw(tmp_path, {"line": "Hello", "offer": OFFER})
    (part,) = re.findall(r'<div class="talk-offer".*?</div>', html)
    assert part.count("<button") == 1
    assert OFFER["line"] in part and OFFER["button"] in part
    (link,) = re.findall(r"<a .*?</a>", part)
    assert 'href="https://open-meteo.com/"' in link
    assert re.sub(r"<[^>]+>", "", link) == "Weather by Open-Meteo.com"
    assert 'rel="noopener noreferrer"' in link and 'target="_blank"' in link


@needs_packages
def test_nothing_else_in_the_box_competes_with_it(tmp_path):
    """Not beside a question, a save question, an answer that comes in, or the microphone."""
    box = {"line": "Hello", "offer": OFFER}
    others = [
        {"question": "Which one?"},
        {"toSave": {"line": "You mentioned dairy. Save this?"}},
        {"isListening": True},
        {"isWriting": True},
        {"isWorking": True},
    ]
    for html in draw(tmp_path, *[box | other for other in others], {"line": "Hello"}):
        assert "talk-offer" not in html
        assert "Open-Meteo" not in html


def test_the_page_never_says_that_a_dish_suits_the_weather():
    lines = (SRC / "menu" / "talkLines.js").read_text(encoding="utf-8")
    said = [line for line in lines.splitlines() if "°" in line or "raining" in line]
    assert len(said) >= 3
    for word in ("perfect", "ideal", "best", "suits", "goes well", "great for"):
        assert not any(word in line.casefold() for line in said)
