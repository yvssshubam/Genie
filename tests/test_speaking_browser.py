"""Genie's voice on the page: Gnani's sound first, and the browser's own voice as the backup. Node
runs our own files, with a pretend player and a pretend server."""

from pathlib import Path

from tests.test_voice_browser import BROWSER, run

# `server` holds the next answers: a sound, an error code, or a promise. "play" fails when
# `mayPlay` is false. The clock is the test's own.
PLAYER = (
    BROWSER
    + """
globalThis.mayPlay = true
globalThis.voices = ['en-IN', 'hi-IN']
URL.createObjectURL = (sound) => sound.name ?? 'silence'
URL.revokeObjectURL = () => {}
globalThis.Audio = class {
  src = ''
  paused = true
  async play() {
    if (!globalThis.mayPlay) throw new Error('NotAllowedError')
    log.push('play ' + this.src)
    this.paused = false
  }
  pause() { if (this.src) log.push('pause'); this.paused = true }
}
const server = []
globalThis.fetch = async (path, { body }) => {
  log.push(['asked', path, JSON.parse(body)])
  const next = await server.shift()
  if (next instanceof Error) throw next
  if (typeof next === 'string') return { ok: false, json: async () => ({ code: next }) }
  return { ok: true, blob: async () => next }
}
const rest = () => new Promise((done) => setImmediate(done))
const { readAloud, stopReading, wakePlayer } = await import('./startSpeaking.js')
const one = { text: 'Two dishes fit.', language: 'english', answer: { message_id: 1 } }
const other = { text: 'Kaunsi?', language: 'hinglish', answer: { message_id: 2 } }
"""
)
ASKED = ["asked", "/api/voice/answer", {"message_id": 1}]
BROWSER_READS = ["Two dishes fit.", "en-IN"]


def played(code: str) -> list:
    """Without the "pause" and "quiet" that every start begins with."""
    return [one for one in run(code, PLAYER) if one not in ("quiet", "pause")]


def test_gnani_reads_it_and_the_browser_stays_silent():
    assert played("server.push({ name: 'a' }); await readAloud(one)") == [ASKED, "play a"]


def test_the_same_answer_is_asked_for_once():
    code = "server.push({ name: 'a' }); await readAloud(one); await readAloud(one); stopReading()"
    assert played(code + "; await readAloud(one)") == [ASKED, "play a", "play a", "play a"]


def test_an_answer_that_was_stopped_while_loading_is_not_asked_for_again():
    code = "server.push({ name: 'a' }); const first = readAloud(one); stopReading(); await first"
    assert played(code) == [ASKED]
    assert played(code + "; await readAloud(one)") == [ASKED, "play a"]


def test_a_new_answer_silences_the_old_one_that_comes_late():
    code = """
    let late; server.push(new Promise((done) => { late = done }), { name: 'b' })
    const first = readAloud(one); await readAloud(other); late({ name: 'a' }); await first
    """
    assert [one for one in played(code) if isinstance(one, str)] == ["play b"]


def test_the_browser_reads_when_gnani_fails_and_nothing_is_tried_again():
    for problem in ("'SPEAKING_BUSY'", "'SPEAKING_FAILED'", "new Error('no internet')"):
        code = f"server.push({problem}); await readAloud(one); await readAloud(one)"
        assert played(code) == [ASKED, BROWSER_READS, BROWSER_READS]
        code = f"server.push({problem}, {{ name: 'b' }}); await readAloud(one); "
        assert played(code + "await readAloud(other)")[-1] == "play b"  # the next one: Gnani again


def test_without_a_key_or_at_the_limit_only_the_browser_reads():
    for problem in ("SPEAKING_OFF", "TOO_MANY_TRIES"):
        code = f"server.push('{problem}'); await readAloud(one); await readAloud(other)"
        assert played(code) == [ASKED, BROWSER_READS, ["Kaunsi?", "hi-IN"]]


def test_the_browser_reads_when_gnani_is_slow_and_the_sound_is_kept():
    code = """
    let late; server.push(new Promise((done) => { late = done }))
    const first = readAloud(one); pass(5900); await rest(); log.push('still waiting')
    pass(200); await first; late({ name: 'a' }); await rest(); await readAloud(one)
    """
    assert played(code) == [ASKED, "still waiting", BROWSER_READS, "play a"]


def test_the_browser_reads_when_the_sound_may_not_play():
    assert played("mayPlay = false; server.push({ name: 'a' }); await readAloud(one)") == [
        ASKED,
        BROWSER_READS,
    ]


def test_stop_ends_both_voices():
    log = run(
        "server.push({ name: 'a' }); await readAloud(one); log.push('-'); stopReading()", PLAYER
    )
    assert log[log.index("-") :] == ["-", "pause", "quiet"]


def test_what_only_the_page_knows_is_read_by_the_browser():
    assert played("await readAloud({ ...one, answer: null })") == [BROWSER_READS]
    assert played("await readAloud({ ...one, text: '' })") == []


def test_a_tap_wakes_the_player_once():
    assert played("await wakePlayer(); await wakePlayer()") == ["play silence"]


def test_the_page_stops_the_voice_in_every_case():
    """The microphone, a new message, another page, and a page that is closed."""
    src = Path(__file__).parent.parent / "web" / "src"
    menu = (src / "menu" / "MenuSide.jsx").read_text("utf-8")
    assert "useEffect(() => stopReading, [path])" in menu
    assert "function beforeSending() {\n    stopReading()" in menu
    assert "onStart: beforeSending" in menu
    assert "function toggleMic() {\n    stopReading()" in menu
    start = (src / "voice" / "startSpeaking.js").read_text("utf-8")
    assert "addEventListener('pagehide', stopReading)" in start


def test_the_page_knows_when_something_is_being_read():
    """So that the status of an order never speaks over Genie."""
    code = """
const { isReading } = await import('./startSpeaking.js')
const seen = [isReading()]
let bring
server.push(new Promise((done) => { bring = done }))
const first = readAloud(one)
seen.push(isReading())  // the sound is still loading
bring({ name: 'a' }); await first
seen.push(isReading())
stopReading()
seen.push(isReading())
server.push('SPEAKING_FAILED'); await readAloud(other)
seen.push(isReading())  // the browser's own voice
log.length = 0; log.push(...seen.map(Boolean))
"""
    assert run(code, PLAYER) == [False, True, True, False, True]
