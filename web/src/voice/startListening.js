// Who listens: Gnani, or the browser when Gnani didn't answer last time.
import { canListen } from './listen.js'
import { listenWithGnani } from './listenWithGnani.js'
import { canRecord } from './record.js'
import { listenUntilSilent } from './untilSilent.js'

export const canHear = canRecord || canListen

// These stay true for a while: no key, or the limit is reached. Then the browser listens until the
// page is loaded again. After any other problem, it listens only once.
const STAYS = ['LISTENING_OFF', 'TOO_MANY_TRIES']

let browserIsNext = false
let isOff = false

// Takes the calls of both services, and gives { stop, cancel, isBrowser }.
export function startListening(options) {
  const isBrowser = canListen && (!canRecord || isOff || browserIsNext)
  browserIsNext = false
  if (isBrowser) return { ...listenUntilSilent(options), isBrowser }
  const onFail = (code) => {
    browserIsNext = true
    if (STAYS.includes(code)) isOff = true
  }
  return { ...listenWithGnani({ ...options, onFail }), isBrowser }
}
