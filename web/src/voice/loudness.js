// Is somebody speaking? Decided from how loud it is, because the words come only at the end.
const QUIET = 0.01 // never speech, even in a silent room. The loudest possible sound is 1
const LOUD = 0.06 // always speech, also right at the start, when we don't know the room yet
const LOUDER_THAN_THE_ROOM = 3 // times
const ROOM_GROWS = 1.005 // each time we look: a room may get louder, but only slowly
const IN_A_ROW = 3 // a click or a tap is shorter

// Gives a function that is called again and again with the loudness, and answers yes or no.
export function makeEar() {
  let room = Infinity
  let loudInARow = 0
  return function hearsSpeech(loudness) {
    room = Math.max(Math.min(loudness, room * ROOM_GROWS), QUIET / LOUDER_THAN_THE_ROOM)
    const isLoud = loudness > Math.min(room * LOUDER_THAN_THE_ROOM, LOUD)
    loudInARow = isLoud ? loudInARow + 1 : 0
    return loudInARow >= IN_A_ROW
  }
}

// How loud these pieces of a sound wave are together, from 0 to 1.
export function loudnessOf(wave) {
  let sum = 0
  for (const height of wave) sum += height * height
  return Math.sqrt(sum / wave.length)
}
