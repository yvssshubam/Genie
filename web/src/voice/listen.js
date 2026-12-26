// Speech to text, with the browser's own feature: free, and without a key. Some browsers send the
// sound to their own speech service.
//
// This is the only file that knows how listening works. To use another service, keep the inputs and
// the answer of listen() as they are, and keep the browser as the backup.
const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition

export const canListen = Boolean(Recognition)

const LANGUAGES = { english: 'en-IN', hinglish: 'hi-IN' }

const BLOCKED = 'The microphone is blocked. Please type.'
const NOTHING_HEARD = 'I didn’t hear anything. Try again, or type.'
const PROBLEMS = {
  'not-allowed': BLOCKED,
  'service-not-allowed': BLOCKED,
  'audio-capture': 'I found no microphone. Please type.',
  'no-speech': NOTHING_HEARD,
}
const NO_ANSWER = 'I can’t listen right now. Please type.'

// Listens until the person stops speaking.
//   onStart()         the microphone is on now. Before that, the browser may ask for permission
//   onWords(text)     everything heard so far, again and again
//   onEnd(problem)    always the last call. `problem` is a short line for the person, or null
// Gives { stop, cancel }. stop() keeps the words. After cancel() nothing is called any more.
export function listen({ language, onStart, onWords, onEnd }) {
  const recognition = new Recognition()
  let isOver = false
  let hasWords = false
  let problem = null

  function end() {
    if (isOver) return
    isOver = true
    onEnd(hasWords ? null : (problem ?? NOTHING_HEARD))
  }

  recognition.lang = LANGUAGES[language] ?? LANGUAGES.english
  recognition.interimResults = true
  recognition.onstart = () => {
    if (!isOver) onStart()
  }
  recognition.onresult = (event) => {
    const words = [...event.results].map((result) => result[0].transcript).join('').trim()
    if (isOver || !words) return
    hasWords = true
    onWords(words)
  }
  recognition.onerror = ({ error }) => {
    problem = PROBLEMS[error] ?? NO_ANSWER
  }
  recognition.onend = end // it also comes after an error
  try {
    recognition.start()
  } catch {
    problem = NO_ANSWER
    queueMicrotask(end)
  }

  return {
    stop: () => recognition.stop(),
    cancel() {
      isOver = true
      recognition.abort()
    },
  }
}
