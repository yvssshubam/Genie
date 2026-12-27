"""The page "Connect an app": what a person copies into an AI app. Node runs the real page here,
with a pretend server. No database, no AI."""

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WEB = ROOT / "web"
PRETEND = (Path(__file__).parent / "pretend_react.js").as_posix()
ADDRESS = "https://twiggy.example/mcp"
KEYS = ["twg_key_first-made-up", "twg_key_second-made-up"]
SIGN_IN = "ChatGPT and Gemini on the web need a sign-in that Twiggy doesn't have yet."

pytestmark = pytest.mark.skipif(
    not (WEB / "node_modules" / "vite").exists(), reason="run npm ci in web first"
)

# `texts` is what the page says, `copied` what its copy buttons give, `told` every place where a key
# must never be: addresses, the storage of the browser and the console.
PAGE = """
import { createServer } from 'vite'
const given = JSON.parse(process.argv[1])
const told = []
const asked = []
const copied = []
globalThis.window = globalThis
globalThis.location = { pathname: '/keys' }
globalThis.history = {
  pushState: (...all) => told.push(all), replaceState: (...all) => told.push(all),
}
const storage = { getItem: () => null, setItem: (...all) => told.push(all) }
Object.defineProperty(globalThis, 'localStorage', { value: storage })
Object.defineProperty(globalThis, 'sessionStorage', { value: storage })
const clipboard = { writeText: async (text) => copied.push(text) }
Object.defineProperty(globalThis, 'navigator', { value: { clipboard } })
const print = console.log
for (const name of ['log', 'info', 'warn', 'error', 'debug']) {
  console[name] = (...all) => told.push(all.map(String))
}
const waiting = [...given.keys]
globalThis.fetch = async (path, options = {}) => {
  asked.push(path)
  const list = { mcp_url: given.address, keys: [] }
  if (options.method === 'POST') list.key = waiting.shift()
  return new Response(JSON.stringify(list), { status: 200 })
}

const vite = await createServer({
  root: process.cwd(), configFile: false, logLevel: 'error', appType: 'custom',
  cacheDir: given.cache,
  optimizeDeps: { noDiscovery: true },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null, fs: { strict: false } },
  resolve: { alias: [{ find: /^react(-dom)?$/, replacement: given.pretend }] },
})
const { show, close } = await vite.ssrLoadModule(given.pretend)
const { default: Keys } = await vite.ssrLoadModule('/src/browse/Keys.jsx')

// Also runs the components inside the page. Gives the texts, the buttons, the links and the form.
function read(one, found) {
  if (one === null || one === undefined || typeof one === 'boolean') return found
  if (Array.isArray(one)) one.forEach((part) => read(part, found))
  else if (typeof one !== 'object') found.texts.push(String(one))
  else if (typeof one.type === 'function') {
    if (one.key) found.names.push(one.key)
    read(one.type(one.props), found)
  } else {
    if (one.type === 'button') found.buttons.push(one.props)
    if (one.type === 'form') found.form = one.props
    if (one.props.href) told.push(one.props.href)
    read(one.props.children, found)
  }
  return found
}
const empty = () => ({ texts: [], buttons: [], names: [], form: null })
const Whole = () => read(Keys(), empty())
const settle = async () => {
  let page
  for (let round = 0; round < 4; round += 1) {
    page = show(Whole)
    await new Promise((done) => setTimeout(done, 5))
  }
  return page
}
const seen = (page) => ({ text: page.texts.join(' '), names: page.names })

const before = seen(await settle())
const pages = []
for (let turn = 0; turn < given.keys.length; turn += 1) {
  show(Whole).form.onSubmit({ preventDefault() {} })
  const page = await settle()
  for (const button of page.buttons.filter((one) => one.className === 'add-quiet')) {
    await button.onClick()
  }
  pages.push({ ...seen(page), copied: copied.splice(0), after: seen(await settle()) })
}
close()
const again = seen(await settle())
await vite.close()
print(JSON.stringify({ before, pages, again, told, asked }))
"""


@pytest.fixture(scope="module")
def page(tmp_path_factory) -> dict:
    given = {
        "address": ADDRESS,
        "keys": KEYS,
        "pretend": PRETEND,
        "cache": tmp_path_factory.mktemp("vite").as_posix(),
    }
    done = subprocess.run(
        ["node", "--input-type=module", "-e", PAGE, json.dumps(given)],
        cwd=WEB,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'"))


def test_the_page_says_first_what_a_key_can_do(page):
    text = plain(page["before"]["text"])
    assert "You approve every order on Twiggy." in text
    assert SIGN_IN in text
    assert "Bearer" not in text


def test_any_app_gets_the_address_the_header_and_its_value(page):
    first = page["pages"][0]
    assert first["copied"][:3] == [ADDRESS, "Authorization", f"Bearer {KEYS[0]}"]
    for label in ("Address", "Header name", "Header value"):
        assert label in first["text"]


def test_the_ready_texts_for_claude_code_and_cursor_are_still_there(page):
    copied = page["pages"][0]["copied"]
    server = {"url": ADDRESS, "headers": {"Authorization": f"Bearer {KEYS[0]}"}}
    assert json.loads(copied[-1]) == {"mcpServers": {"twiggy": server}}
    command = "claude mcp add --transport http twiggy"
    assert f'{command} {ADDRESS} --header "Authorization: Bearer {KEYS[0]}"' in copied
    assert KEYS[0] in copied


def test_the_steps_come_after_the_three_values(page):
    text = plain(page["pages"][0]["text"])
    parts = ["Header value", "Connectors", "Add custom connector", "Request headers", "mcp.json"]
    places = [text.index(part) for part in parts]
    assert places == sorted(places)


def test_a_key_is_shown_once_and_never_goes_anywhere_else(page):
    assert KEYS[0] in page["pages"][0]["text"]
    assert KEYS[0] not in page["pages"][1]["text"]
    assert not any(key in page["again"]["text"] for key in KEYS)
    for key in KEYS:
        assert key not in json.dumps([page["told"], page["asked"]])


def test_the_buttons_of_a_new_key_do_not_say_copied(page):
    first, second = page["pages"]
    assert "Copied" in first["after"]["text"]
    # Another name makes React start the part of the new key again.
    assert first["names"] and first["names"] != second["names"]


def test_the_profile_page_speaks_of_all_ai_apps():
    text = (WEB / "src" / "browse" / "FoodRulesPage.jsx").read_text("utf-8")
    assert "<h2>Your AI apps</h2>" in text
    assert "Claude and Cursor" not in text


def test_the_readme_has_the_same_and_no_real_key():
    text = plain((ROOT / "README.md").read_text("utf-8"))
    assert "https://genie-mu-three.vercel.app/mcp" in text
    assert "Bearer <your key>" in text
    assert SIGN_IN in text
    assert "You approve every order on Twiggy." in text
    assert "| Sign in with Twiggy (OAuth) | Not built |" in text
    assert "twg_" not in text
