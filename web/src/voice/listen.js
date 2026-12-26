// Speech to text, with the browser's own feature: free, and without a key. Some browsers send the
// sound to their own speech service.
//
// This is the only file that knows how listening works. To use another service, keep the inputs and
// the answer of listen() as they are, and keep the browser as the backup. When a message is over is
// decided in untilSilent.js, for every service.
const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition

export const canListen = Boolean(Recognition)

const LANGUAGES = { english: 'en-IN', hinglish: 'hi-IN' }

const BLOCKED = 'The microphone is blocked. Please type.'
const NO_ANSWER = 'I can’t listen right now. Please type.'
const PROBLEMS = {
  'not-allowed': BLOCKED,
  'service-not-allowed': BLOCKED,
  'audio-capture': 'I found no microphone. Please type.',
}

// Chrome on Android ends after each sentence, also when we ask it to go on. And when we ask, it
// gives each guess as one more finished result: "make", "make it", "make it two". So there we ask for
// one sentence at a time, and the last guess is the right one.
const ONE_BY_ONE = /Android/i.test(window.navigator?.userAgent ?? '')

const SHORT_ROUND = 500 // milliseconds. A browser that ends sooner gets a rest before the next round
const LONGEST_STOP = 1000 // some browsers never say that they have stopped

// Listens until it is stopped. The browser ends by itself after a pause or some silence. Then a new
// round starts quietly, and the words of the rounds before are kept.
//   onStart()         the microphone is on now. Before that, the browser may ask for permission
//   onWords(text)     everything heard so far, again and again
//   onSound()         somebody starts to speak. The words come a moment later
//   onEnd(problem)    always the last call. `problem` is a short line for the person, or null
// Gives { stop, cancel }. stop() waits for the last words. After cancel() nothing is called any more.
export function listen({ language, onStart, onWords, onSound, onEnd }) {
  let recognition
  let before = '' // the words of the rounds before
  let now = '' // the words of this round
  let hasStarted = false
  let isResting = false
  let isStopping = false
  let isOver = false

  function end(problem) {
    if (isOver) return
    isOver = true
    onEnd(problem)
  }

  function startRound() {
    if (isOver) return
    const round = new Recognition()
    const startedAt = Date.now()
    let problem = null
    recognition = round
    isResting = false
    round.lang = LANGUAGES[language] ?? LANGUAGES.english
    round.interimResults = true
    round.continuous = !ONE_BY_ONE
    round.onstart = () => {
      if (isOver || hasStarted) return
      hasStarted = true
      onStart()
    }
    round.onspeechstart = () => {
      if (!isOver) onSound()
    }
    round.onresult = ({ results }) => {
      const words = wordsOf(results)
      if (isOver || round !== recognition || !words) return
      now = words
      onWords(join(before, now))
    }
    round.onerror = ({ error }) => {
      // Silence is no problem here: untilSilent.js decides when it was too long.
      if (error !== 'no-speech') problem = PROBLEMS[error] ?? NO_ANSWER
    }
    // It also comes after an error.
    round.onend = () => {
      if (isOver || round !== recognition) return
      if (isStopping || problem) return end(problem)
      before = join(before, now)
      now = ''
      if (Date.now() - startedAt >= SHORT_ROUND) return startRound()
      isResting = true
      setTimeout(startRound, SHORT_ROUND)
    }
    try {
      round.start()
    } catch {
      queueMicrotask(() => end(NO_ANSWER))
    }
  }

  startRound()
  return {
    stop() {
      if (isResting) return end(null)
      isStopping = true
      setTimeout(() => end(null), LONGEST_STOP)
      recognition.stop()
    },
    cancel() {
      isOver = true
      recognition.abort()
    },
  }
}

function wordsOf(results) {
  const all = [...results]
  if (ONE_BY_ONE) return all.at(-1)?.[0].transcript.trim() ?? ''
  return all.filter((result, index) => !isGuess(result, all[index + 1])).map(textOf).join('').trim()
}

const textOf = (result) => result[0].transcript

// A phone that shows the "Desktop site" doesn't say that it is Android. Its guesses are called
// finished, with a confidence of 0, and the next result says the same words again.
function isGuess(result, next) {
  if (!next || !result.isFinal || result[0].confidence !== 0) return false
  return `${textOf(next).trim()} `.toLowerCase().startsWith(`${textOf(result).trim()} `.toLowerCase())
}

const join = (...parts) => parts.filter(Boolean).join(' ')
