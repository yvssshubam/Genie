"""Listening and speaking in the browser, with a pretend browser voice. Node runs our own files."""

import json
import re
import subprocess
from pathlib import Path

VOICE = Path(__file__).parent.parent / "web" / "src" / "voice"
SOURCES = {one.name: one.read_text(encoding="utf-8") for one in VOICE.iterdir()}

# A browser that hears what the test tells it, and writes down what it should say.
BROWSER = """
const log = []
globalThis.window = globalThis
globalThis.addEventListener = () => {}
class Recognition {
  constructor() { globalThis.mic = this }
  start() { log.push('mic on ' + this.lang) }
  stop() { log.push('mic stop'); this.onend() }
  abort() { log.push('mic abort'); this.onerror({ error: 'aborted' }); this.onend() }
  hear(...parts) { this.onresult({ results: parts.map((transcript) => [{ transcript }]) }) }
}
globalThis.webkitSpeechRecognition = Recognition
globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } }
globalThis.speechSynthesis = {
  getVoices: () => (globalThis.voices ?? []).map((lang) => ({ lang })),
  speak: (one) => log.push([one.text, one.lang]),
  cancel: () => log.push('quiet'),
}
"""
LISTEN = """
const { listen } = await import('./listen.js')
const start = (language) => listen({
  language,
  onStart: () => log.push('listening'),
  onWords: (words) => log.push('words: ' + words),
  onEnd: (problem) => log.push(['end', problem]),
})
"""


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


def test_the_words_come_while_the_person_speaks():
    log = run(
        LISTEN
        + "const one = start('english'); mic.onstart(); mic.hear('no'); mic.hear('no ', 'peanuts')"
        + "\none.stop()"
    )
    assert log == [
        "mic on en-IN",
        "listening",
        "words: no",
        "words: no peanuts",
        "mic stop",
        ["end", None],
    ]


def test_a_hinglish_chat_listens_for_hindi():
    assert run(LISTEN + "start('hinglish')") == ["mic on hi-IN"]


def test_a_refused_microphone_gives_one_short_line():
    log = run(LISTEN + "start('english'); mic.onerror({ error: 'not-allowed' }); mic.onend()")
    assert log[1:] == [["end", "The microphone is blocked. Please type."]]


def test_nothing_heard_gives_one_short_line():
    words = ["end", "I didn’t hear anything. Try again, or type."]
    start = LISTEN + "start('english'); mic.onstart(); "
    assert run(start + "mic.onerror({ error: 'no-speech' }); mic.onend()")[-1] == words
    assert run(start + "mic.onend()")[-1] == words  # some browsers just end


def test_an_unknown_problem_has_words_too():
    log = run(LISTEN + "start('english'); mic.onerror({ error: 'network' }); mic.onend()")
    assert log[-1] == ["end", "I can’t listen right now. Please type."]


def test_a_microphone_that_does_not_start():
    code = "Recognition.prototype.start = () => { throw new Error('busy') }\n"
    log = run(code + LISTEN + "start('english'); await null")
    assert log == [["end", "I can’t listen right now. Please type."]]


def test_after_cancel_nothing_more_comes():
    log = run(LISTEN + "const one = start('english'); mic.onstart(); one.cancel(); mic.hear('yes')")
    assert log == ["mic on en-IN", "listening", "mic abort"]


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


def test_one_file_listens_and_one_file_speaks():
    """So another voice service can be put in later, in one place each."""
    src = VOICE.parent
    code = {one: one.read_text("utf-8") for one in src.rglob("*") if one.suffix in (".js", ".jsx")}
    listens = [one.name for one, text in code.items() if "SpeechRecognition" in text]
    speaks = [one.name for one, text in code.items() if re.search("speechSynthesis", text)]
    assert (listens, speaks) == (["listen.js"], ["speak.js"])
    assert "fetch(" not in "".join(SOURCES.values())  # no service of ours or of others
