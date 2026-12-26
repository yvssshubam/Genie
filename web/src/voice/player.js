// Plays one sound file at a time.
import { makeWav } from './wav.js'

const player = window.Audio ? new window.Audio() : null
let isAwake = false

// Gives true when the sound has started, and false when this browser can't or may not play it.
export async function play(sound) {
  if (!player) return false
  URL.revokeObjectURL(player.src) // the one before
  player.src = URL.createObjectURL(sound)
  try {
    await player.play()
    return true
  } catch {
    return false
  }
}

export const isPlaying = () => Boolean(player) && !player.paused && !player.ended

export function stopPlaying() {
  player?.pause()
}

// An iPhone plays a sound only when this player has already played one during a tap. The answer comes
// seconds after the tap, so the tap itself plays a very short silence. Once is enough.
export async function wakePlayer() {
  if (!isAwake) isAwake = await play(makeWav([new Float32Array(160)]))
}
