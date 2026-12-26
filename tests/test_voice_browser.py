"""Listening and speaking in the browser, with a pretend browser voice. Node runs our own files."""

import json
import re
import subprocess
from pathlib import Path

VOICE = Path(__file__).parent.parent / "web" / "src" / "voice"
SOURCES = {one.name: one.read_text(encoding="utf-8") for one in VOICE.iterdir()}

# A browser that hears what the test tells it, and writes down what it should say. The clock is the
# test's own too: pass(ms) lets time go by.
BROWSER = """
const { mock } = await import('node:test')
mock.timers.enable({ apis: ['setTimeout', 'Date'] })
const pass = (milliseconds) => mock.timers.tick(milliseconds)
const log = []
globalThis.window = globalThis
globalThis.addEventListener = () => {}
class Recognition {
  constructor() { globalThis.mic = this }
  start() { log.push('mic on ' + this.lang) }
  stop() { log.push('mic stop'); this.onend() }
  abort() { log.push('mic abort'); this.onerror({ error: 'aborted' }); this.onend() }
  hear(...parts) { this.onresult({ results: parts.map((transcript) => [{ transcript }]) }) }
  fail(error) { this.onerror({ error }); this.onend() }
}
globalThis.webkitSpeechRecognition = Recognition
globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } }
globalThis.speechSynthesis = {
  getVoices: () => (globalThis.voices ?? []).map((lang) => ({ lang })),
  speaking: false,
  speak(one) { log.push([one.text, one.lang]); this.speaking = true },
  cancel() { log.push('quiet'); this.speaking = false },
}
"""
ANDROID = (
    BROWSER
    + """
Object.defineProperty(globalThis, 'navigator', { value: { userAgent: 'Linux; Android 16' } })
"""
)
LISTEN = """
const { listenUntilSilent } = await import('./untilSilent.js')
const start = (language = 'english') => listenUntilSilent({
  language,
  onStart: () => log.push('listening'),
  onWords: (words) => log.push('words: ' + words),
  onEnd: ({ problem, isFinished }) => log.push(['end', problem, isFinished]),
})
"""
BLOCKED = "The microphone is blocked. Please type."
NOTHING_HEARD = "I didn’t hear anything. Try again, or type."
NO_ANSWER = "I can’t listen right now. Please type."


def run(code: str, browser: str = BROWSER) -> list:
    """What happened, in order."""
    done = subprocess.run(
        ["node", "--input-type=module"],
        input=f"{browser}\n{code}\nconsole.log(JSON.stringify(log))",
        capture_output=True,
        cwd=VOICE,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


# Listening


def words_in(log: list) -> list[str]:
    return [one[7:] for one in log if isinstance(one, str) and one.startswith("words: ")]


def test_the_words_come_while_the_person_speaks():
    log = run(
        LISTEN
        + "const one = start(); mic.onstart(); mic.hear('no'); mic.hear('no ', 'peanuts')"
        + "\none.stop()"
    )
    assert log == [
        "mic on en-IN",
        "listening",
        "words: no",
        "words: no peanuts",
        "mic stop",
        ["end", None, False],
    ]


def test_a_hinglish_chat_listens_for_hindi():
    assert run(LISTEN + "start('hinglish')") == ["mic on hi-IN"]


def test_a_short_pause_does_not_end_the_listening():
    """The cause of the first bug: without `continuous`, a browser ends at the first pause."""
    log = run(LISTEN + "start(); log.push([mic.continuous, mic.interimResults])")
    assert log[-1] == [True, True]


def test_when_the_browser_ends_too_early_it_starts_again_and_keeps_the_words():
    log = run(
        LISTEN
        + "start(); mic.onstart(); pass(900); mic.hear('something spicy'); pass(700); mic.onend()\n"
        + "mic.onstart(); mic.hear('no'); mic.hear('no peanuts'); pass(900); mic.onend()\n"
        + "mic.onstart(); mic.hear('please')"
    )
    assert words_in(log) == [
        "something spicy",
        "something spicy no",
        "something spicy no peanuts",
        "something spicy no peanuts please",
    ]
    assert log.count("listening") == 1  # quietly: the page doesn't see it
    assert not [one for one in log if isinstance(one, list)]


def test_the_browser_may_end_with_silence_before_the_first_word():
    log = run(
        LISTEN + "start(); mic.onstart(); pass(5000); mic.fail('no-speech'); mic.hear('dosa')"
    )
    assert log == ["mic on en-IN", "listening", "mic on en-IN", "words: dosa"]


def test_a_late_answer_of_an_old_round_repeats_nothing():
    log = run(
        LISTEN
        + "start(); const first = mic; pass(900); mic.hear('two dosas'); mic.onend()\n"
        + "first.hear('two dosas'); first.onend(); mic.hear('and one idli')"
    )
    assert words_in(log) == ["two dosas", "two dosas and one idli"]
    assert log.count("mic on en-IN") == 2


def test_android_gives_each_guess_as_one_more_result():
    log = run(
        LISTEN
        + "start(); log.push([mic.continuous]); pass(900)\n"
        + "mic.hear('make'); mic.hear('make', 'make it')\n"
        + "mic.hear('make', 'make it', 'make it two'); mic.onend(); mic.hear('please')",
        ANDROID,
    )
    assert [False] in log  # it would end by itself anyway, and would repeat the words
    assert words_in(log) == ["make", "make it", "make it two", "make it two please"]


def test_an_android_phone_that_shows_the_desktop_site():
    """It doesn't say that it is Android. A computer is sure of its results, so there a word that
    was really said twice stays."""
    says = """
const result = (transcript, confidence) =>
  Object.assign([{ transcript, confidence }], { isFinal: true })
start()
mic.onresult({ results: [result('make', 0), result('make it', 0), result('make it two', 1)] })
mic.onresult({ results: [result('no', 0.9), result(' no peanuts', 0.9)] })
"""
    assert words_in(run(LISTEN + says)) == ["make it two", "no no peanuts"]


def test_an_empty_last_result_loses_no_words():
    log = run(
        LISTEN
        + "start(); mic.hear('make it two'); pass(900); mic.hear(''); mic.onend()\nmic.hear('ok')"
    )
    assert words_in(log)[-1] == "make it two ok"


def test_a_browser_that_always_ends_at_once_gets_a_rest():
    log = run(
        LISTEN + "start(); mic.onend(); log.push('rest'); pass(499); log.push('later'); pass(1)"
    )
    assert log == ["mic on en-IN", "rest", "later", "mic on en-IN"]


# When a message is over


def test_the_two_times_are_in_one_place():
    code = "const { SEND_AFTER, GIVE_UP_AFTER } = await import('./untilSilent.js')\n"
    assert run(code + "log.push(SEND_AFTER, GIVE_UP_AFTER)") == [2500, 10_000]
    for name, text in SOURCES.items():
        assert name == "untilSilent.js" or not re.search(r"\b(2_?500|10_?000)\b", text)


def test_silence_after_the_words_ends_it():
    log = run(
        LISTEN
        + "start(); mic.onstart(); mic.hear('dosa'); pass(2499); log.push('not yet'); pass(1)"
    )
    assert log[-3:] == ["not yet", "mic abort", ["end", None, True]]


def test_new_words_start_the_time_again_and_the_same_words_do_not():
    log = run(
        LISTEN
        + "start(); mic.hear('two'); pass(2000); mic.hear('two dosas'); pass(2000)\n"
        + "mic.hear('Two dosas.'); log.push('still on'); pass(500)"
    )
    assert log[-3:] == ["still on", "mic abort", ["end", None, True]]


def test_the_time_goes_on_while_the_browser_starts_again():
    log = run(LISTEN + "start(); mic.hear('dosa'); pass(1000); mic.onend(); pass(1500)")
    assert log[-1] == ["end", None, True]


def test_somebody_who_goes_on_speaking_is_not_cut_off():
    """The words come later than their first sound. A loud room can use that only once."""
    more = "start(); mic.hear('dosa'); pass(2400); mic.onspeechstart(); pass(2400); "
    log = run(LISTEN + more + "mic.hear('dosa and idli'); log.push('on'); pass(2500)")
    assert log[-3:] == ["on", "mic abort", ["end", None, True]]
    log = run(LISTEN + more + "mic.onspeechstart(); log.push('on'); pass(100)")
    assert log[-3:] == ["on", "mic abort", ["end", None, True]]


def test_ten_seconds_without_a_word_ends_it_and_nothing_is_finished():
    log = run(
        LISTEN
        + "start(); mic.onstart(); pass(5000); mic.fail('no-speech')\n"
        + "mic.onspeechstart(); pass(4999); log.push('not yet'); pass(1)"
    )
    assert log[-3:] == ["not yet", "mic abort", ["end", NOTHING_HEARD, False]]


def test_the_time_starts_when_the_microphone_is_on():
    """Not while the browser still asks for permission."""
    assert run(LISTEN + "start(); pass(60000)") == ["mic on en-IN"]


def test_a_tap_ends_it_and_the_message_is_not_finished():
    log = run(LISTEN + "const one = start(); mic.hear('dosa'); pass(2400); one.stop(); pass(9000)")
    assert log[-2:] == ["mic stop", ["end", None, False]]


def test_the_last_words_after_a_tap_still_count():
    code = "Recognition.prototype.stop = () => {}\n"  # it ends a moment later, or never says so
    log = run(
        code
        + LISTEN
        + "const one = start(); mic.hear('two'); one.stop(); mic.hear('two dosas'); pass(9000)"
    )
    assert log[-2:] == ["words: two dosas", ["end", None, False]]


def test_after_cancel_nothing_more_comes():
    log = run(
        LISTEN + "const one = start(); mic.onstart(); one.cancel(); mic.hear('yes'); pass(20000)"
    )
    assert log == ["mic on en-IN", "listening", "mic abort"]
    log = run(LISTEN + "const one = start(); mic.hear('yes'); one.cancel(); pass(20000)")
    assert log == ["mic on en-IN", "words: yes", "mic abort"]


# Problems


def test_a_refused_microphone_gives_one_short_line():
    log = run(LISTEN + "start(); mic.fail('not-allowed'); pass(20000)")
    assert log == ["mic on en-IN", ["end", BLOCKED, False]]


def test_an_unknown_problem_ends_it_and_keeps_the_words():
    """Also when another tab takes the microphone: starting again would go on for ever."""
    for error in ("network", "aborted"):
        log = run(LISTEN + f"start(); mic.hear('dosa'); mic.fail('{error}'); pass(20000)")
        assert log[1:] == ["words: dosa", ["end", NO_ANSWER, False]]


def test_a_microphone_that_does_not_start():
    code = "Recognition.prototype.start = () => { throw new Error('busy') }\n"
    log = run(code + LISTEN + "start(); await null")
    assert log == [["end", NO_ANSWER, False]]


# What happens with the words then

NEXT = """
const { nextStep } = await import('./nextStep.js')
const asked = []
const yes = async (text) => { asked.push(text); return true }
const no = async () => false
const broken = async () => { throw new Error('no connection') }
const step = async (isFinished, orderWaits, isYes) => log.push(
  await nextStep({ text: 'ok', isFinished, orderWaits, isYes }),
)
"""


def test_a_finished_message_is_sent_and_a_stopped_one_is_kept():
    log = run(NEXT + "await step(true, false, yes); await step(false, false, yes); log.push(asked)")
    assert log == ["send", "keep", []]  # the server is asked only beside an order


def test_a_yes_to_an_order_is_never_sent_by_itself():
    assert run(NEXT + "await step(true, true, yes); await step(false, true, yes)") == ["order"] * 2
    assert run(NEXT + "await step(true, true, no)") == ["send"]
    assert run(NEXT + "await step(true, true, broken)") == ["keep"]  # it may be one


def test_a_browser_that_can_not_listen_or_speak():
    code = "const { canListen } = await import('./listen.js')\n"
    code += "const { canSpeak, speak, stopSpeaking } = await import('./speak.js')\n"
    code += "speak('Hello', 'english'); stopSpeaking(); log.push(canListen, canSpeak)"
    assert run(code, "const log = []; globalThis.window = globalThis") == [False, False]


# Speaking

SPEAK = "const { speak } = await import('./speak.js')\n"


def test_it_speaks_sentence_by_sentence_and_stops_the_old_one():
    log = run(SPEAK + "speak('Two dishes fit. Rated 4.5 today.\\n1, Dosa', 'english')")
    assert log == [
        "quiet",
        ["Two dishes fit.", "en-IN"],
        ["Rated 4.5 today.", "en-IN"],
        ["1, Dosa", "en-IN"],
    ]


def test_the_voice_fits_the_language():
    def language(chat: str, *voices: str) -> str:
        code = f"globalThis.voices = {json.dumps(voices)}\n{SPEAK}speak('Dosa', '{chat}')"
        return run(code)[-1][1]

    assert language("english", "en-US", "hi-IN", "en-IN") == "en-IN"
    assert language("english", "en-US", "hi-IN") == "en-US"
    assert language("hinglish", "en-IN", "hi_IN") == "hi-IN"  # Android writes it so
    assert language("hinglish", "en-US", "en-IN") == "en-IN"  # no Hindi voice here
    assert language("hinglish") == "hi-IN"


# The shape of the code


def test_one_file_knows_each_part_of_the_browser():
    """So another voice service can be put in later, in one place each."""
    src = VOICE.parent
    code = {one: one.read_text("utf-8") for one in src.rglob("*") if one.suffix in (".js", ".jsx")}
    listens = [one.name for one, text in code.items() if "SpeechRecognition" in text]
    speaks = [one.name for one, text in code.items() if re.search("speechSynthesis", text)]
    records = [one.name for one, text in code.items() if "new MediaRecorder" in text]
    assert (listens, speaks, records) == (["listen.js"], ["speak.js"], ["record.js"])
    assert "fetch(" not in "".join(SOURCES.values())  # only api.js, and it asks only our server
