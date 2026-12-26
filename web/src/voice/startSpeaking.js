// Who reads an answer aloud: Gnani, or the browser's own voice when Gnani doesn't answer in time.
import { loadVoice, within } from '../api.js'
import { isPlaying, play, stopPlaying, wakePlayer } from './player.js'
import { isSpeaking, speak, stopSpeaking } from './speak.js'

// The backup must be there, so a browser without a voice of its own has no speaker button.
export { canSpeak } from './speak.js'

const SLOW = 6_000 // milliseconds. Then the browser starts to read
const MOST_KEPT = 20

// These stay true for a while: no key, or a limit is reached. Then only the browser reads, until the
// page is loaded again.
const STAYS = ['SPEAKING_OFF', 'TOO_MANY_TRIES']

const sounds = new Map() // the words -> the promise of their sound, or of null when it failed
let isOff = false
let isLoading = false // a sound is on its way
let turn = 0 // goes up with each new answer and each stop, so a late sound stays silent

// { text, language, answer }: the words for the browser's voice, and which answer it is for our
// server. Without `answer`, only the browser can read it.
export async function readAloud({ text, language, answer }) {
  stopReading()
  if (!text) return
  const mine = turn
  isLoading = true
  const sound = await soundOf(text, answer)
  if (mine === turn) isLoading = false
  if (mine !== turn || (sound && (await play(sound))) || mine !== turn) return
  speak(text, language)
}

// An answer is being read, or will be in a moment.
export const isReading = () => isLoading || isPlaying() || isSpeaking()

export function stopReading() {
  turn += 1
  isLoading = false
  stopPlaying()
  stopSpeaking()
}

// For a tap that brings an answer to be read.
export { wakePlayer }

// Each answer is asked for once, also when it is played again, or was stopped while it was loading.
async function soundOf(text, answer) {
  if (!sounds.has(text)) {
    if (!answer || isOff) return null
    const loading = loadVoice(answer).catch((error) => {
      if (STAYS.includes(error.code)) isOff = true
      return null
    })
    sounds.set(text, loading)
    if (sounds.size > MOST_KEPT) sounds.delete(sounds.keys().next().value)
  }
  return within(SLOW, sounds.get(text)).catch(() => null) // too slow now, but kept for the next time
}

// The voice would go on after the page is gone.
window.addEventListener('pagehide', stopReading)
