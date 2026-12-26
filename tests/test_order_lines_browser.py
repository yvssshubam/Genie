"""The status lines on the page: none comes twice, and the stream closes, reconnects and has a
backup. Node runs our own files, with a pretend server and the test's own clock."""

import json
import subprocess
from pathlib import Path

SRC = Path(__file__).parent.parent / "web" / "src"

LINES = """
const { addUpdates, NO_UPDATES, newsOf, newerOf, withoutLines } = await import('./orderUpdates.js')
const { logOf } = await import('./chat/chatLog.js')
const at = (minute) => new Date(Date.UTC(2026, 11, 26, 12, minute)).toISOString()
const order = (id, status, minute = 0) => ({
  order_id: id, status, placed_at: at(0), since: at(minute),
  line: status === 'PLACED' ? null : `${id} ${status}`,
})
const all = (...answers) => answers.reduce(addUpdates, NO_UPDATES)
const texts = (known) => known.lines.map((line) => line.text)
const show = (value) => console.log(JSON.stringify(value))
"""

# EventSource and setTimeout are ours. `log` has what the page did.
FOLLOW = """
const { mock } = await import('node:test')
mock.timers.enable({ apis: ['setTimeout'] })
const log = []
let last
globalThis.EventSource = class {
  constructor(path) { this.path = path; this.on = {}; last = this; log.push('open') }
  addEventListener(name, run) { this.on[name] = run }
  close() { if (!this.isClosed) log.push('close'); this.isClosed = true }
}
const { followOrders } = await import('./followOrders.js')
let answers = async () => {}
const ask = () => { log.push('ask'); return answers() }
const start = () => followOrders({ onAnswer: (answer) => log.push(answer.orders), ask })
const pass = async (seconds) => {
  for (let one = 0; one < seconds; one += 1) {
    mock.timers.tick(1000)
    await new Promise((done) => setImmediate(done))
  }
}
const send = (orders) => last.onmessage({ data: JSON.stringify({ orders }) })
const show = (value) => console.log(JSON.stringify(value))
"""


def run(start: str, code: str):
    done = subprocess.run(
        ["node", "--input-type=module", "--eval", start + code],
        capture_output=True,
        cwd=SRC,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


# The lines


def test_each_change_gives_one_line():
    code = """
const known = all([order('a', 'PLACED')], [order('a', 'ACCEPTED', 1)], [order('a', 'ACCEPTED', 1)],
  [order('a', 'PREPARING', 3)], [order('a', 'OUT_FOR_DELIVERY', 9)], [order('a', 'DELIVERED', 20)])
show(texts(known))
"""
    steps = ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
    assert run(LINES, code) == [f"a {status}" for status in steps]


def test_a_reconnect_repeats_nothing_and_shows_only_the_status_now():
    code = """
const before = all([order('a', 'ACCEPTED', 1)])
const same = addUpdates(before, [order('a', 'ACCEPTED', 1)])
const later = addUpdates(before, [order('a', 'OUT_FOR_DELIVERY', 9)])
show([same === before, texts(later)])
"""
    assert run(LINES, code) == [True, ["a ACCEPTED", "a OUT_FOR_DELIVERY"]]


def test_a_slow_answer_never_goes_back():
    code = """
const now = all([order('a', 'PREPARING', 3)])
const older = addUpdates(now, [order('a', 'ACCEPTED', 1)])
const without = addUpdates(now, [])  // asked before the order was placed
const cancelled = all([order('b', 'CANCELLED', 1)], [order('b', 'ACCEPTED', 1)])
show([older === now, without === now, cancelled.orders[0].status])
"""
    assert run(LINES, code) == [True, True, "CANCELLED"]


def test_after_a_reload_the_status_of_each_order_is_there_once():
    code = """
const known = all([order('b', 'ACCEPTED', 8), order('a', 'PREPARING', 3)])
show([texts(known), newsOf(known.lines, []).map((line) => line.text)])
"""
    both = ["a PREPARING", "b ACCEPTED"]  # in the order in which they happened
    assert run(LINES, code) == [both, both]


def test_the_talk_box_shows_the_newest_line_of_an_order_until_it_is_closed():
    code = """
const first = all([order('a', 'ACCEPTED', 1)])
const closed = first.lines.map((line) => line.id)
const later = addUpdates(first, [order('a', 'PREPARING', 3)])
const names = (...given) => newsOf(...given).map((line) => line.text)
show([names(first.lines, []), names(first.lines, closed), names(later.lines, closed),
  names(later.lines, later.lines.map((line) => line.id))])
"""
    assert run(LINES, code) == [["a ACCEPTED"], [], ["a PREPARING"], []]


def test_an_order_that_had_ended_before_the_page_was_opened_is_no_news():
    code = """
const known = all([order('a', 'DELIVERED', 20)])
const seen = all([order('a', 'PREPARING', 3)], [order('a', 'DELIVERED', 20)])
show([newsOf(known.lines, []), newsOf(seen.lines, []).map((line) => line.text)])
"""
    assert run(LINES, code) == [[], ["a DELIVERED"]]


def test_only_a_change_that_the_person_was_here_for_is_read_aloud():
    code = """
const known = all([order('a', 'ACCEPTED', 1)], [order('a', 'PREPARING', 3)])
show(known.lines.map((line) => line.isChange))
"""
    assert run(LINES, code) == [False, True]


def test_a_new_chat_starts_without_the_old_lines():
    code = """
const cleared = withoutLines(all([order('a', 'ACCEPTED', 1)]))
const same = addUpdates(cleared, [order('a', 'ACCEPTED', 1)])
const later = addUpdates(cleared, [order('a', 'PREPARING', 3)])
show([texts(cleared), texts(same), texts(later)])
"""
    assert run(LINES, code) == [[], [], ["a PREPARING"]]


def test_the_log_has_each_line_where_it_happened():
    code = """
const said = (id, role, text, minute) => ({ id, role, text, steps: [], created_at: at(minute) })
const messages = [
  said(1, 'user', 'hi', 2), said(2, 'order', 'placed', 4), said(3, 'user', 'more', 9)]
const { lines } = all([order('old', 'DELIVERED', 0), order('a', 'ACCEPTED', 5)],
  [order('a', 'PREPARING', 30)])
show([logOf({ messages }, lines).map((one) => one.text), logOf({ messages: [] }, []).length])
"""
    log, only_the_warning = run(LINES, code)
    assert log[1:] == ["hi", "placed", "a ACCEPTED", "more", "a PREPARING"]
    assert "personal details" in log[0] and only_the_warning == 1


def test_the_order_page_takes_the_newer_status_and_keeps_the_address():
    code = """
const page = { ...order('a', 'ACCEPTED', 1), address_text: '12 MG Road' }
const next = newerOf(page, [order('b', 'DELIVERED', 9), order('a', 'PREPARING', 3)])
const back = newerOf({ ...page, status: 'CANCELLED' }, [order('a', 'ACCEPTED', 1)])
show([next.status, next.address_text, back.status, newerOf(page, []) === page,
  newerOf(null, [order('a', 'ACCEPTED', 1)])])
"""
    assert run(LINES, code) == ["PREPARING", "12 MG Road", "CANCELLED", True, None]


# The stream


def test_the_answers_come_from_the_stream_and_nothing_is_asked():
    code = """
const stop = start()
send(['one']); await pass(20); last.on.ping(); await pass(20); send(['two'])
stop(); await pass(300)
show([last.path, log])
"""
    assert run(FOLLOW, code) == ["/api/orders/live", ["open", ["one"], ["two"], "close"]]


def test_after_four_minutes_it_connects_again_at_once():
    log = run(FOLLOW, "start(); send(['one']); last.on.again(); send(['one']); show(log)")
    assert log == ["open", ["one"], "close", "open", ["one"]]


def test_a_lost_connection_goes_back_to_asking_every_10_seconds():
    code = """
start(); send(['one']); last.onerror(); await pass(35)
show(log)
"""
    assert run(FOLLOW, code) == ["open", ["one"], "close", "ask", "ask", "ask", "ask"]


def test_a_stream_that_falls_silent_counts_as_lost():
    log = run(
        FOLLOW, "start(); await pass(24); const early = [...log]; await pass(1); show([early, log])"
    )
    assert log == [["open"], ["open", "close", "ask"]]


def test_an_answer_that_fails_changes_nothing_and_it_asks_again():
    code = """
answers = async () => { throw { code: 'NO_CONNECTION' } }
start(); last.onerror(); await pass(25)
show(log)
"""
    assert run(FOLLOW, code) == ["open", "close", "ask", "ask", "ask"]


def test_after_a_minute_of_asking_the_stream_is_tried_again():
    code = "start(); last.onerror(); await pass(60); send(['back']); await pass(20); show(log)"
    assert run(FOLLOW, code) == ["open", "close", *["ask"] * 6, "open", ["back"]]


def test_stop_ends_the_asking_too():
    code = "const stop = start(); last.onerror(); stop(); await pass(120); show(log)"
    assert run(FOLLOW, code) == ["open", "close", "ask"]


# What the page does with them. These parts need React, so only their text is checked here.


def source(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def test_the_stream_runs_only_for_a_visible_tab_with_an_active_order():
    hook = source("useOrders.js")
    assert "const isFollowing = isOn && isVisible && (live.length > 0 || isLost)" in hook
    assert "if (isFollowing) return followOrders(" in hook
    assert "visibilitychange" in source("useIsVisible.js")


def test_a_status_line_is_silent_while_genie_speaks_or_the_mic_is_open():
    menu = source("menu/MenuSide.jsx")
    start = menu.index("function readStatus(")
    body = menu[start : menu.index("\n  }\n", start)]
    for reason in (
        "!speaker.isOn",
        "isReading()",
        "voice.isListening",
        "voice.isWriting",
        "!isFree",
    ):
        assert reason in body
    assert "answer" not in body  # so only the browser's own voice reads it, never Gnani


def test_the_order_page_does_not_ask_every_10_seconds():
    page = source("menu/StatusPage.jsx")
    assert "if (isHere) return" in page  # it asks only until the order is loaded
