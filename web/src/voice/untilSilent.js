// Decides when a spoken message is over, while the browser listens. The two times are only here, and
// listenWithGnani.js uses them too.
import { listen } from './listen.js'
import { NOTHING_HEARD } from './problems.js'

export const SEND_AFTER = 2500 // milliseconds of silence after the last words. Then the message is sent
export const GIVE_UP_AFTER = 10_000 // milliseconds without a single word. Then nothing is sent

// Listens until the person has finished.
//   onStart()                      as in listen.js
//   onWords(text)                  as in listen.js
//   onEnd({ problem, isFinished }) always the last call. `isFinished`: they spoke and then fell silent.
//                                  Not after stop(), and not after a problem
// Gives { stop, cancel }, as listen.js does.
export function listenUntilSilent({ language, onStart, onWords, onEnd }) {
  let timer
  let words = ''
  let isStopping = false
  let mayWaitForWords = true

  function waitFor(milliseconds, answer) {
    clearTimeout(timer)
    if (isStopping) return
    timer = setTimeout(() => {
      microphone.cancel()
      onEnd(answer)
    }, milliseconds)
  }
  const waitForSilence = () => waitFor(SEND_AFTER, { problem: null, isFinished: true })

  const microphone = listen({
    language,
    onStart() {
      onStart()
      waitFor(GIVE_UP_AFTER, { problem: NOTHING_HEARD, isFinished: false })
    },
    onWords(text) {
      onWords(text)
      // The browser often sends the same words once more, some time after they were said.
      if (letters(text) === letters(words)) return
      words = text
      mayWaitForWords = true
      waitForSilence()
    },
    // They go on speaking, and the words of it are not here yet. Only once, or a loud room would keep
    // the microphone open for ever.
    onSound() {
      if (!words || !mayWaitForWords) return
      mayWaitForWords = false
      waitForSilence()
    },
    onEnd(problem) {
      clearTimeout(timer)
      onEnd({ problem: problem ?? (words ? null : NOTHING_HEARD), isFinished: false })
    },
  })

  return {
    stop() {
      isStopping = true
      clearTimeout(timer)
      microphone.stop()
    },
    cancel() {
      clearTimeout(timer)
      microphone.cancel()
    },
  }
}

const letters = (text) => text.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '')
