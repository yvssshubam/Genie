"""The heading of the first menu page: the weather offer, or a line for the time of day. Node runs
the real page of the menu, with a pretend React. The answers of our server are made up here, so no
weather service is ever asked."""

import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import get_args

import pytest

from app.policy.weather_offer import WeatherOffer
from tests.helpers import open_chat
from tests.test_silent_status import SRC, WEB, needs_packages, run_pages, with_status
from tests.test_start_over_page import draw, page_of

RAIN = {"reason": "rain", "city": "Mumbai", "degrees": 24, "wish": "Something spicy"}
COLD = {"reason": "cold", "city": "Delhi", "degrees": 12, "wish": "Something spicy"}
HOT = {"reason": "hot", "city": "Pune", "degrees": 36, "wish": "Something mild"}


def india(hour: int, minute: int = 0, second: int = 0) -> int:
    """A moment of one day in India, in milliseconds."""
    zone = timezone(timedelta(hours=5, minutes=30))
    return int(datetime(2026, 12, 27, hour, minute, second, tzinfo=zone).timestamp() * 1000)


# One page after the other. `weather`: the answer, or "broken" or "never". `acts`: what happens.
# `at`: the time, else 8 PM. `early`: App.jsx asked for the weather, together with the page.
LOOK = """
const { default: OpenMenu } = await vite.ssrLoadModule('/src/pieces/OpenMenu.jsx')
const { askWeather } = await vite.ssrLoadModule('/src/menu/askWeather.js')
const real = globalThis.fetch
const later = (milliseconds) => new Promise((done) => setTimeout(done, milliseconds))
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
  before = chat = {
    ...given.before, language: now.language ?? 'english', ai_state: now.ai ?? 'ready',
    allergy_question: now.asksToSave ? ['dairy'] : [],
  }
  Date.now = () => now.at
  early = now.early ? askWeather() : null
  known = addUpdates(NO_UPDATES, now.orders ?? [])
  const look = () => {
    const { offer, line, placeholder } = talkBox.props
    const shown = offer ? { line, icon: offer.icon, button: offer.button } : null
    return { offer: shown, line, placeholder, path: location.pathname, questions }
  }
  await settle(4)
  const steps = [look()]
  for (const act of now.acts ?? []) {
    if (act === 'release') release()
    if (act === 'wait') await later(1300) // longer than the heading waits for the weather
    if (act.weather !== undefined) now.weather = act.weather
    if (act === 'tap') talkBox.props.offer.onTake()
    if (act === 'cart') talkBox.props.onCart() // the cart was emptied in another tab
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
    cuisine = "/api/menu/cuisine?name=Desserts"
    others = {cuisine: chat.browser.get(cuisine).json()}
    return page | {"after": chat.page(), "stream": "data: [DONE]\n\n", "others": others}


def see(given: dict, *pages: dict) -> list[dict]:
    return run_pages(given | {"pages": [{"at": india(20)} | page for page in pages]}, LOOK)


def lines(one: dict) -> list[str]:
    return [step["line"] for step in one["steps"]]


def offers(one: dict) -> list[bool]:
    return [step["offer"] is not None for step in one["steps"]]


LINES = [
    (RAIN, "It’s raining in Mumbai. Something spicy?", "rain", "Show me something spicy"),
    (COLD, "It’s 12° in Delhi. Something spicy?", "cold", "Show me something spicy"),
    (HOT, "It’s 36° in Pune. Something mild?", "hot", "Show me something mild"),
]
PLACEHOLDERS = {False: "What do you feel like eating?", True: "What do you feel like?"}
LANGUAGES = ["english", "hinglish"]  # of the chat before. The first page is always English


@needs_packages
@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("is_phone", [False, True])
def test_the_words_of_each_offer(given, language, is_phone):
    page = {"language": language, "isPhone": is_phone}
    seen = see(given, *[page | {"weather": weather} for weather, *_ in LINES])
    for (_, line, icon, button), one in zip(LINES, seen, strict=True):
        step = one["steps"][-1]
        assert step["offer"] == {"line": line, "icon": icon, "button": button}
        assert step["placeholder"] == PLACEHOLDERS[is_phone]
        assert (one["said"], one["sent"]) == ([], [])  # it is not read aloud, and sends nothing


RAINY = "It’s raining in Mumbai. Something spicy?"
DINNER = "Up for some dinner?"

TIMES = [
    ((0, 0), "Hungry?"),
    ((5, 29, 59), "Hungry?"),  # the day in London begins one second later
    ((5, 30), "Hungry?"),
    ((9, 59, 59), "Hungry?"),
    ((10, 0), "Up for some breakfast?"),
    ((11, 59, 59), "Up for some breakfast?"),
    ((12, 0), "Up for some lunch?"),
    ((15, 59, 59), "Up for some lunch?"),
    ((16, 0), "Up for a snack?"),
    ((18, 59, 59), "Up for a snack?"),
    ((19, 0), "Up for some dinner?"),
    ((22, 59, 59), "Up for some dinner?"),
    ((23, 0), "Hungry?"),
    ((23, 59, 59), "Hungry?"),
]


@pytest.mark.parametrize("zone", ["UTC", "America/New_York", "Asia/Tokyo"])
def test_the_line_goes_by_the_time_in_india(zone):
    """The clock of the phone may be in another country."""
    code = """
    import { mealAt } from './src/menu/mealTime.js'
    import { FIRST_PAGE } from './src/menu/talkLines.js'
    const times = JSON.parse(process.argv.at(-1))
    const here = new Date(times[0]).getHours()
    console.log(JSON.stringify([here, times.map((time) => FIRST_PAGE[mealAt(time)])]))
    """
    times = json.dumps([india(*moment) for moment, _ in TIMES])
    command = ["node", "--input-type=module", "-e", f"process.env.TZ = '{zone}'\n{code}", times]
    done = subprocess.run(command, cwd=WEB, capture_output=True, encoding="utf-8", check=True)
    here, seen = json.loads(done.stdout)
    assert here == {"UTC": 18, "America/New_York": 13, "Asia/Tokyo": 3}[zone]
    assert seen == [line for _, line in TIMES]


@needs_packages
@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("is_phone", [False, True])
def test_without_an_offer_the_heading_is_a_line_for_the_time_of_day(given, language, is_phone):
    moments = {
        3: "Hungry?",
        11: "Up for some breakfast?",
        13: "Up for some lunch?",
        17: "Up for a snack?",
        20: "Up for some dinner?",
    }
    page = {"weather": None, "language": language, "isPhone": is_phone}
    seen = see(given, *[page | {"at": india(hour)} for hour in moments])
    for line, one in zip(moments.values(), seen, strict=True):
        (step,) = one["steps"]
        assert (step["line"], step["offer"]) == (line, None)
        assert step["placeholder"] == PLACEHOLDERS[is_phone]
        assert (one["said"], one["sent"]) == ([], [])  # only text


@needs_packages
def test_an_empty_cart_is_said_in_english_too(given):
    (one,) = see(given, {"weather": RAIN, "language": "hinglish", "acts": ["cart"]})
    assert lines(one) == [RAINY, f"Your cart is empty now. {DINNER}"]
    assert offers(one) == [True, False]


@needs_packages
def test_the_heading_is_empty_until_we_know_the_weather(given):
    """It never says one thing first and then another."""
    pages = [{"weather": one, "isSlow": True, "acts": ["release"]} for one in (RAIN, None)]
    rain, dry = see(given, *pages)
    assert lines(rain) == ["", RAINY]
    assert lines(dry) == ["", DINNER]


@needs_packages
def test_a_late_answer_waits_until_the_page_is_opened_again(given):
    acts = ["wait", "release", {"go": "/cuisine/desserts"}, {"go": "/"}]
    (one,) = see(given, {"weather": RAIN, "isSlow": True, "acts": acts})
    pick = "Pick a dish, or tell me more"
    assert lines(one) == ["", DINNER, DINNER, pick, RAINY]


@needs_packages
def test_the_heading_stays_when_the_page_opens_again_with_other_weather(given):
    """The newer answer comes while the person already reads the heading."""
    away, back = {"go": "/cuisine/desserts"}, {"go": "/"}
    acts = [{"weather": None}, away, back, away, back]
    (one,) = see(given, {"weather": RAIN, "acts": acts})
    pick = "Pick a dish, or tell me more"
    assert lines(one) == [RAINY, RAINY, pick, RAINY, pick, DINNER]


@needs_packages
def test_the_answer_that_app_asked_for_is_used(given):
    (one,) = see(given, {"weather": RAIN, "early": True})
    assert (lines(one), one["steps"][0]["questions"]) == ([RAINY], 1)


@needs_packages
@pytest.mark.parametrize("weather", ["broken", "never"])
def test_a_failed_weather_service_is_no_offer_and_no_error(given, weather):
    (one,) = see(given, {"weather": weather, "acts": ["wait"]})
    step = one["steps"][-1]
    assert (step["offer"], step["line"]) == (None, DINNER)


@needs_packages
def test_other_words_in_the_heading_come_first(given):
    """The offer is only there instead of the line for the time of day."""
    no_ai, save = see(
        given, {"weather": RAIN, "ai": "used_up"}, {"weather": RAIN, "asksToSave": True}
    )
    assert "free AI" in lines(no_ai)[0] and offers(no_ai) == [False]
    assert lines(save) == [DINNER] and offers(save) == [False]


@needs_packages
def test_the_placeholder_of_the_other_pages_stays(given):
    (cuisine,) = see(given, {"weather": None, "path": "/cuisine/desserts"})
    assert cuisine["steps"][0]["placeholder"] == "Tell me in your own words"


@needs_packages
def test_a_tap_sends_the_words_on_the_button(given):
    for offer, button in ((RAIN, "Show me something spicy"), (HOT, "Show me something mild")):
        for language in LANGUAGES:
            page = {"weather": offer, "language": language, "acts": ["tap", {"go": "/"}, "reopen"]}
            (one,) = see(given, page)
            assert [(sent["text"], sent["how"]) for sent in one["sent"]] == [(button, "tapped")]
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


BOX = {
    "line": RAINY,
    "isFirstLine": True,
    "offer": {"icon": "rain", "button": "Show me something spicy"},
    "placeholder": "What do you feel like eating?",
}


def heading_of(html: str) -> str:
    (heading,) = re.findall(r'<p class="talk-line.*?</p>', html)
    return heading


@needs_packages
def test_each_kind_of_weather_has_its_own_icon(tmp_path):
    """It is only decoration: a screen reader reads just the sentence."""
    kinds = get_args(WeatherOffer.model_fields["reason"].annotation)  # what the server can send
    shapes = set()
    for html in draw(tmp_path, *[BOX | {"offer": BOX["offer"] | {"icon": one}} for one in kinds]):
        heading = heading_of(html)
        (icon,) = re.findall(r"<svg.*?</svg>", heading)
        assert 'aria-hidden="true"' in icon and heading.index(icon) < heading.index(RAINY)
        assert re.sub(r"<[^>]+>", "", heading) == RAINY
        (shape,) = re.findall(r'<path d="(M[^"]+)"', icon)
        shapes.add(shape)
    assert len(shapes) == len(kinds) == 3


@needs_packages
def test_no_other_heading_has_an_icon(tmp_path):
    first = {"line": DINNER, "isFirstLine": True}
    others = [first, first | {"line": ""}, {"line": "Hello"}, BOX | {"offer": None}]
    for html in draw(tmp_path, *others):
        assert "<svg" not in heading_of(html)


@needs_packages
def test_the_heading_one_button_and_the_credit_link(tmp_path):
    (html,) = draw(tmp_path, BOX)
    assert html.count(RAINY) == 1  # the heading, and no second row below the text box
    assert RAINY in heading_of(html)
    assert html.index(RAINY) < html.index("talk-offer") < html.index("<form")
    (part,) = re.findall(r'<div class="talk-offer".*?</div>', html)
    assert part.count("<button") == 1 and "Show me something spicy" in part
    (link,) = re.findall(r"<a .*?</a>", part)
    assert 'href="https://open-meteo.com/"' in link
    assert re.sub(r"<[^>]+>", "", link) == "Weather by Open-Meteo.com"
    assert 'rel="noopener noreferrer"' in link and 'target="_blank"' in link


@needs_packages
def test_the_text_box_has_a_label_and_the_new_placeholder(tmp_path):
    (html,) = draw(tmp_path, BOX)
    (field,) = re.findall(r"<input[^>]*>", html)
    assert 'aria-label="Tell Twiggy what you feel like"' in field
    assert 'placeholder="What do you feel like eating?"' in field


@needs_packages
def test_nothing_else_in_the_box_competes_with_it(tmp_path):
    question, plain, *speaking = draw(
        tmp_path,
        BOX | {"question": "Which one?"},
        {"line": "Hello"},
        BOX | {"isListening": True},
        BOX | {"isWriting": True},
    )
    for html in (question, plain):
        assert "talk-offer" not in html and "Open-Meteo" not in html
    # While the person speaks, the line is still about the weather, so the credit stays beside it.
    for html in speaking:
        assert "Show me something spicy" not in html and "Open-Meteo" in html


def test_the_page_never_says_that_a_dish_suits_the_weather():
    lines = (SRC / "menu" / "talkLines.js").read_text(encoding="utf-8")
    said = [line for line in lines.splitlines() if "°" in line or "raining" in line]
    assert len(said) >= 3
    for word in ("perfect", "ideal", "best", "suits", "goes well", "great for"):
        assert not any(word in line.casefold() for line in said)
