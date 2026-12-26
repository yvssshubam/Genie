"""Listening with Gnani on the page: a pretend microphone and a pretend server, and Node runs our
own files."""

import io
import wave

import pytest

from tests.test_voice_browser import BLOCKED, BROWSER, NOTHING_HEARD, run

TRY_AGAIN = "That didn’t work. Try again, or type."
CUT_SHORT = "Too long. Check the words, then tap Send."

# `room` is how loud it is now. `server` answers a spoken message.
MICROPHONE = (
    BROWSER.replace("['setTimeout', 'Date']", "['setTimeout', 'setInterval', 'Date']")
    + """
globalThis.room = 0.001
globalThis.server = async () => [200, { text: 'kuch teekha', is_cut: false }]
const track = { stop: () => log.push('mic off') }
const mediaDevices = { getUserMedia: async () => ({ getTracks: () => [track] }) }
Object.defineProperty(globalThis, 'navigator', { value: { mediaDevices } })
globalThis.MediaRecorder = class {
  state = 'inactive'
  start() { this.state = 'recording' }
  stop() {
    this.state = 'inactive'
    this.ondataavailable({ data: new Blob(['sound']) })
    this.onstop()
  }
}
globalThis.AudioContext = class {
  resume = async () => {}
  close = async () => {}
  createMediaStreamSource() { return { connect() {} } }
  createAnalyser() {
    return { fftSize: 8, getFloatTimeDomainData: (wave) => wave.fill(globalThis.room) }
  }
}
globalThis.OfflineAudioContext = class {
  decodeAudioData = async () => ({
    numberOfChannels: 2,
    getChannelData: (index) => Float32Array.from([1, -1, 0.5, 9].map((one) => one * (1 - index))),
  })
}
globalThis.fetch = async (path, { method, headers, body, signal }) => {
  log.push([method, path, headers['Content-Type'], body.size])
  signal.addEventListener('abort', () => log.push('asking stopped'))
  const [status, answer] = await globalThis.server()
  return { ok: status === 200, json: async () => answer }
}
const { startListening } = await import('./startListening.js')
const settle = async () => {
  for (let i = 0; i < 40; i++) await null
  await new Promise(setImmediate)
}
const start = () => startListening({
  language: 'english',
  onStart: () => log.push('listening'),
  onWriting: () => log.push('got it'),
  onWords: (words) => log.push('words: ' + words),
  onEnd: ({ problem, isFinished }) => log.push(['end', problem, isFinished]),
})
const speak = (milliseconds) => { room = 0.2; pass(milliseconds); room = 0.001 }
"""
)
SENT = ["POST", "/api/voice/words", "audio/wav", 52]


def listen(code: str) -> list:
    return run(code, MICROPHONE)


def test_silence_after_the_words_sends_the_sound_and_then_the_message():
    log = listen(
        "start(); await settle(); pass(1000); speak(1000); pass(2300); log.push('still on')\n"
        "pass(300); await settle()"
    )
    assert log == [
        *("listening", "still on", "mic off", "got it", SENT, "words: kuch teekha"),
        ["end", None, True],
    ]


def test_a_short_pause_does_not_end_it():
    log = listen(
        "start(); await settle(); speak(500); pass(2000); speak(500); pass(2000); speak(500)\n"
        "log.push('still on')"
    )
    assert log == ["listening", "still on"]


def test_ten_seconds_without_speech_send_nothing():
    log = listen("start(); await settle(); pass(9900); log.push('on'); pass(100); await settle()")
    assert log == ["listening", "on", "mic off", ["end", NOTHING_HEARD, False]]


def test_a_click_is_no_speech():
    log = listen("start(); await settle(); pass(500); speak(100); pass(9500); await settle()")
    assert log[-1] == ["end", NOTHING_HEARD, False]


def test_a_loud_room_is_not_speech_after_a_moment():
    code = "const { makeEar } = await import('./loudness.js'); const hears = makeEar()\n"
    code += (
        "const ask = (loud, times) => { let one; while (times--) one = hears(loud); return one }\n"
    )
    code += "log.push(ask(0.03, 50), ask(0.1, 5), ask(0.03, 5), ask(0.002, 5), ask(0.02, 5))"
    assert run(code) == [False, True, False, False, True]


def test_a_tap_keeps_the_words_in_the_box():
    log = listen("const one = start(); await settle(); speak(500); one.stop(); await settle()")
    assert log[-2:] == ["words: kuch teekha", ["end", None, False]]


def test_after_30_seconds_the_words_wait_for_the_person():
    """The end is missing, and it may be an allergy."""
    log = listen("start(); await settle(); speak(29000); await settle()")
    assert log[-3:] == [SENT, "words: kuch teekha", ["end", CUT_SHORT, False]]
    cut = "server = async () => [200, { text: 'no pea', is_cut: true }]\n"
    log = listen(cut + "start(); await settle(); speak(500); pass(2600); await settle()")
    assert log[-2:] == ["words: no pea", ["end", CUT_SHORT, False]]


def test_no_words_in_the_sound():
    code = "server = async () => [200, { text: '', is_cut: false }]\n"
    log = listen(code + "start(); await settle(); speak(500); pass(2600); await settle()")
    assert log[-1] == ["end", NOTHING_HEARD, False]


def test_after_cancel_nothing_more_comes():
    code = "const one = start(); await settle(); speak(500); "
    log = listen(code + "one.cancel(); pass(20000); await settle()")
    assert [each for each in log if each != "mic off"] == ["listening"]
    slow = "server = () => new Promise(() => {})\n"
    log = listen(
        slow + code + "pass(2600); await settle(); one.cancel(); pass(20000); await settle()"
    )
    assert log[-2:] == [SENT, "asking stopped"]


def test_a_tap_before_the_microphone_is_on():
    log = listen("const one = start(); one.stop(); await settle(); pass(20000)")
    assert "listening" not in log and ["end", None, False] in log and SENT not in log


# The backup

ONE_TRY = "one = start(); await settle(); speak(500); pass(2600); await settle(); one.cancel()\n"


def failing(status: int, code: str) -> str:
    return f"let one; server = async () => [{status}, {{ code: '{code}', message: '' }}]\n"


@pytest.mark.parametrize("code", ["LISTENING_BUSY", "LISTENING_FAILED", "SERVER_ERROR"])
def test_after_a_problem_the_browser_listens_once(code):
    log = listen(
        failing(503, code)
        + ONE_TRY
        + "log.push('second'); one = start(); log.push(one.isBrowser); one.cancel()\n"
        + "one = start(); log.push(one.isBrowser)"
    )
    assert ["end", TRY_AGAIN, False] in log
    after = log[log.index("second") :]
    assert after[1] == "mic on en-IN" and [one for one in after if one in (True, False)] == [
        True,
        False,
    ]


@pytest.mark.parametrize("code", ["LISTENING_OFF", "TOO_MANY_TRIES"])
def test_without_a_key_or_above_the_limit_the_browser_goes_on(code):
    again = "one = start(); log.push(one.isBrowser); one.cancel()\n"
    log = listen(failing(503, code) + ONE_TRY + again * 3)
    assert log.count(TRY_AGAIN) == 0 and ["end", TRY_AGAIN, False] in log
    assert [one for one in log if one in (True, False)] == [True] * 3


def test_a_server_that_never_answers():
    slow = "server = () => new Promise(() => {})\n"
    code = "start(); await settle(); speak(500); pass(2600); await settle()\n"
    code += "pass(15000); await settle()"
    log = listen(slow + code + "\nconst two = start(); log.push(two.isBrowser)")
    assert ["end", TRY_AGAIN, False] in log and log[-1] is True


def test_a_blocked_microphone():
    code = "const no = Object.assign(new Error(), { name: 'NotAllowedError' })\n"
    code += "mediaDevices.getUserMedia = async () => { throw no }\n"
    assert listen(code + "start(); await settle()") == [["end", BLOCKED, False]]


def test_a_browser_that_can_not_record_listens_by_itself():
    code = "const { canHear, startListening } = await import('./startListening.js')\n"
    code += "log.push(canHear, startListening({ language: 'hinglish' }).isBrowser)"
    log = run(code)
    assert "mic on hi-IN" in log and [one for one in log if one is True] == [True, True]


# The file


def test_the_file_is_what_the_server_takes():
    code = """
const { makeWav } = await import('./wav.js')
const file = makeWav([Float32Array.from([1, -1, 0.5, 9]), Float32Array.from([1, -1, 0, 9])])
log.push(file.type, [...new Uint8Array(await file.arrayBuffer())])
log.push(makeWav([new Float32Array(40 * 16000)]).size)
"""
    kind, data, longest = run(code)
    with wave.open(io.BytesIO(bytes(data))) as sound:
        assert (sound.getframerate(), sound.getsampwidth(), sound.getnchannels()) == (16000, 2, 1)
        heights = memoryview(sound.readframes(4)).cast("h").tolist()
    assert kind == "audio/wav" and heights == [32767, -32767, 8191, 32767]
    assert longest == 44 + 30 * 16000 * 2
