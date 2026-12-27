"""The status of an order is written on the page and never read aloud. Node runs the real page of
the menu here, with a pretend voice and a pretend server. Gnani is never called."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from app.services.order_updates import LINES, line_for
from tests.helpers import FakeAI, open_chat
from tests.test_chat import with_preview

pytestmark = pytest.mark.usefixtures("one_version")

WEB = Path(__file__).parent.parent / "web"
SRC = WEB / "src"
PRETEND = (Path(__file__).parent / "pretend_react.js").as_posix()

needs_packages = pytest.mark.skipif(
    not (WEB / "node_modules" / "vite").exists(), reason="run npm ci in web first"
)

# Opens the real page. `said` has every sentence of the browser's voice, `asked` every call to our
# server. tests/test_start_over_page.py uses it too.
PAGE = """
import { createServer } from 'vite'
let text = ''
for await (const part of process.stdin) text += part
const given = JSON.parse(text)

const said = []
const asked = []
const json = (value, status = 200) => new Response(JSON.stringify(value), { status })
globalThis.window = globalThis
globalThis.location = { pathname: '/' }
globalThis.history = {
  pushState: (_, __, path) => { location.pathname = path },
  replaceState: (_, __, path) => { location.pathname = path },
}
globalThis.PopStateEvent = Event
globalThis.addEventListener = () => {}
globalThis.removeEventListener = () => {}
globalThis.dispatchEvent = () => true
globalThis.matchMedia = () => ({ matches: true, addEventListener() {}, removeEventListener() {} })
const saved = { 'twiggy-speaks': '1' } // the speaker is on
const localStorage = { getItem: (key) => saved[key] ?? null }
Object.defineProperty(globalThis, 'localStorage', { value: localStorage })
globalThis.SpeechSynthesisUtterance = class { constructor(words) { this.text = words } }
globalThis.speechSynthesis = {
  getVoices: () => [], cancel() {}, speak: (one) => said.push(one.text),
}
globalThis.Audio = class {
  paused = true
  ended = false
  src = ''
  async play() { if (this.src) said.push('a sound') }
  pause() {}
}
URL.createObjectURL = () => 'blob:sound'
URL.revokeObjectURL = () => {}
let chat
globalThis.fetch = async (path, options = {}) => {
  asked.push(path)
  if (path === '/api/voice/answer') {
    return given.gnani ? new Response('a sound') : json({ code: 'SPEAKING_OFF' }, 503)
  }
  if (path === '/api/chat' && options.method === 'POST') {
    chat = given.after
    return new Response(given.stream, { headers: { 'Content-Type': 'text/event-stream' } })
  }
  if (path === '/api/chat') return json(chat)
  if (path === '/api/cart') return json(given.cart)
  if (given.others?.[path]) return json(given.others[path])
  return json({ code: 'NOT_FOUND', message: path }, 404)
}

const pretend = given.pretend
const vite = await createServer({
  root: process.cwd(), configFile: false, logLevel: 'error', appType: 'custom',
  cacheDir: given.cache,
  optimizeDeps: { noDiscovery: true },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null, fs: { strict: false } },
  resolve: { alias: [{ find: /^react(-dom)?$/, replacement: pretend }] },
})
const { show, close } = await vite.ssrLoadModule(pretend)
const { default: MenuSide } = await vite.ssrLoadModule('/src/menu/MenuSide.jsx')
const { default: TalkBox } = await vite.ssrLoadModule('/src/pieces/TalkBox.jsx')
const { addUpdates, NO_UPDATES } = await vite.ssrLoadModule('/src/orderUpdates.js')
const { isLive } = await vite.ssrLoadModule('/src/orderStatus.js')

const nothing = { querySelector: () => null, addEventListener() {}, removeEventListener() {} }
let known
let before
let early = null // the weather answer that App.jsx asked for
const props = () => ({
  path: location.pathname, table: { current: nothing },
  start: { first: given.first, chat: before, weather: early },
  user: given.user, choices: given.choices,
  cart: given.cart, loadCart: async () => given.cartAfter ?? given.cart, loadUser: async () => {},
  orders: {
    live: known.orders.filter(isLive), all: known.orders, lines: known.lines, now: Date.now(),
    loadOrders: async () => {}, clearLines() {},
  },
})
let talkBox
const settle = async (rounds) => {
  for (let round = 0; round < rounds; round += 1) {
    const page = show(MenuSide, props())
    talkBox = page.props.children.flat().find((one) => one?.type === TalkBox)
    await new Promise((done) => setTimeout(done, 5))
  }
}
const voice = () => ({
  said: said.splice(0),
  gnani: asked.splice(0).filter((path) => path.startsWith('/api/voice')).length,
})
const seen = []
"""
STATUS_LINES = """
for (const { path, language, orders } of given.pages) {
  location.pathname = path
  before = chat = { ...given.before, language }
  known = addUpdates(NO_UPDATES, orders.slice(0, 1))
  await settle(4)
  const opened = voice()
  const steps = []
  for (const order of orders.slice(1)) {
    known = addUpdates(known, [order])
    await settle(4)
    const line = talkBox.props.orderNews?.lines.map((one) => one.text) ?? []
    steps.push({ line, ...voice() })
  }
  let answer = null
  if (given.stream) {
    talkBox.props.onSend('where is my order?', false)
    await settle(20)
    answer = { ...voice(), path: location.pathname, talk: JSON.stringify(talkBox.props) }
  }
  seen.push({ opened, steps, answer })
  close()
}
"""
END = """
await vite.close()
console.log(JSON.stringify(seen))
process.exit(0)
"""


def run_pages(given: dict, code: str = STATUS_LINES) -> list[dict]:
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", PAGE + code + END],
        input=json.dumps(given),
        capture_output=True,
        cwd=WEB,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@pytest.fixture
def given(server, play, tmp_path) -> dict:
    """A person with an order on its way, and what their page got from our server."""
    chat = open_chat(server, address_text="77 Secret Street")
    with_preview(chat, play)
    chat.say("yes")
    browser = chat.browser
    (order,) = browser.get("/api/orders/updates").json()["orders"]
    before = chat.page()
    return {
        "chat": chat,
        "order": order,
        "page": {
            "before": before,
            "after": before,
            "stream": None,
            "first": browser.get("/api/menu").json(),
            "cart": browser.get("/api/cart").json(),
            "user": browser.get("/api/me").json(),
            "choices": browser.get("/api/choices").json(),
            "gnani": True,
            "pretend": PRETEND,
            "cache": (tmp_path / "vite").as_posix(),
        },
    }


def with_status(order: dict, status: str, language: str) -> dict:
    line = line_for(language, status, "Mysore Masala Dosa")
    return order | {"status": status, "line": line}


@needs_packages
@pytest.mark.parametrize("gnani", [True, False], ids=["gnani", "browser voice"])
def test_a_status_line_starts_no_speech_and_no_gnani_call(given, gnani):
    order = given["order"]
    ways = (["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"], ["CANCELLED"])
    assert {*ways[0], *ways[1]} == set(LINES)
    pages = [
        {
            "path": path,
            "language": language,
            "orders": [with_status(order, status, language) for status in ("PLACED", *statuses)],
        }
        for path in ("/", "/chat", "/cart", "/cuisine/desserts", f"/orders/{order['order_id']}")
        for language in ("english", "hinglish")
        for statuses in ways
    ]
    for page, seen in zip(
        pages, run_pages(given["page"] | {"pages": pages, "gnani": gnani}), strict=True
    ):
        assert seen["opened"] == {"said": [], "gnani": 0}
        for one, step in zip(page["orders"][1:], seen["steps"], strict=True):
            # written, not read
            assert step == {"line": [one["line"]], "said": [], "gnani": 0}, page["path"]


@needs_packages
@pytest.mark.parametrize("gnani", [True, False], ids=["gnani", "browser voice"])
def test_genie_still_reads_the_answer_to_a_question_about_the_order(given, play, gnani):
    chat = given["chat"]
    play(FakeAI())
    stream = chat.say("where is my order?")
    order = with_status(given["order"], "PLACED", "english")
    page = {"path": "/chat", "language": "english", "orders": [order]}
    more = {"pages": [page], "stream": stream, "after": chat.page(), "gnani": gnani}
    (seen,) = run_pages(given["page"] | more)
    answer = seen["answer"]
    assert answer["gnani"] == 1
    if gnani:
        assert answer["said"] == ["a sound"] * 2  # the short silence of the tap, then Gnani
    else:
        assert "Your order from Chaat Hub 1 is placed." in answer["said"]


@needs_packages
def test_the_total_of_a_dish_from_the_list_is_in_the_talk_box(given, play):
    """The page shows the order itself, but this sentence stays: they may have said a short name."""
    chat, browser = given["chat"], given["chat"].browser
    inputs = {"query": "mysore masala dosa", "restaurant_name": "Chaat Hub 1"}
    play(FakeAI([("search_restaurants", inputs)]))
    chat.say("mysore masala dosa at chaat hub 1?")
    before = chat.page()
    play(FakeAI())
    stream = chat.say("masala dosa kar do")
    after = chat.page()
    words = after["messages"][-1]["text"]
    assert words == "Chaat Hub 1 se Mysore Masala Dosa, total ₹343. Order kar doon?"
    cart = browser.get("/api/cart").json()
    paths = [
        f"/api/previews/{after['messages'][-1]['preview_id']}",
        f"/api/restaurants/{cart['restaurant']['restaurant_id']}/menu",
    ]
    order = with_status(given["order"], "PLACED", "english")
    more = {
        "pages": [{"path": "/chat", "language": "english", "orders": [order]}],
        "before": before,
        "after": after,
        "stream": stream,
        "cart": cart,
        "others": {path: browser.get(path).json() for path in paths},
        "gnani": False,
    }
    (seen,) = run_pages(given["page"] | more)
    assert seen["answer"]["path"] == "/cart"
    assert words in seen["answer"]["talk"]


def test_only_an_answer_or_the_speaker_button_starts_the_voice():
    """No other page or part has a voice. A new one must come here, and be looked at."""
    calls = {}
    for file in SRC.rglob("*.js*"):
        found = re.findall(r"(?<!function )\breadAloud\((.+)\)", file.read_text(encoding="utf-8"))
        if found:
            calls[file.relative_to(SRC).as_posix()] = found
    assert calls == {
        "menu/MenuSide.jsx": ["toRead(newAnswer)"],
        "voice/useSpeaker.js": ["answer"],
    }
