// Listening with Gnani: we record, our server asks Gnani, and all words come at once at the end.
// Hindi comes in English letters. When it fails, startListening.js takes the browser's listening.
import { sendSound } from '../api.js'
import { CUT_SHORT, NOTHING_HEARD, TRY_AGAIN } from './problems.js'
import { record } from './record.js'
import { GIVE_UP_AFTER, SEND_AFTER } from './untilSilent.js'

// The same calls as listenUntilSilent() in untilSilent.js, and two more:
//   onWriting()      the microphone is off, and the words are being written down
//   onFail(code)     Gnani or our server didn't answer. onEnd comes after it
export function listenWithGnani({ onStart, onWriting, onWords, onFail, onEnd }) {
  const request = new AbortController()
  let timer
  let isFinished = false // they fell silent, and didn't tap
  let isStopping = false
  let isCancelled = false

  const recorder = record({
    onStart() {
      onStart()
      timer = setTimeout(() => {
        recorder.cancel() // nobody spoke, so nothing is sent
        onEnd({ problem: NOTHING_HEARD, isFinished: false })
      }, GIVE_UP_AFTER)
    },
    onSound() {
      clearTimeout(timer)
      if (isStopping) return
      timer = setTimeout(() => {
        isFinished = true
        recorder.stop()
      }, SEND_AFTER)
    },
    onStop() {
      clearTimeout(timer)
      onWriting()
    },
    async onEnd({ clip, problem, isFull }) {
      clearTimeout(timer)
      if (!clip) {
        if (problem) onFail('NO_SOUND')
        return onEnd({ problem, isFinished: false })
      }
      let heard
      try {
        heard = await sendSound(clip, request.signal)
      } catch (error) {
        if (isCancelled) return
        request.abort() // when it was too slow, it may still go on
        onFail(error.code)
        return onEnd({ problem: TRY_AGAIN, isFinished: false })
      }
      if (isCancelled) return
      if (!heard.text) return onEnd({ problem: NOTHING_HEARD, isFinished: false })
      onWords(heard.text)
      // The end is missing, and it may be an allergy: the person reads it first.
      const isCut = isFull || heard.is_cut
      onEnd({ problem: isCut ? CUT_SHORT : null, isFinished: isFinished && !isCut })
    },
  })

  return {
    stop() {
      isStopping = true
      clearTimeout(timer)
      recorder.stop()
    },
    cancel() {
      isCancelled = true
      clearTimeout(timer)
      recorder.cancel()
      request.abort()
    },
  }
}
