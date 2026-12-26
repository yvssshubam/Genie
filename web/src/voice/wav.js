// A WAV file: a head of 44 bytes, and then the sound as whole numbers. The server takes only this
// shape: see app/services/listening.py.
export const RATE = 16_000 // numbers a second, enough for speech
const LONGEST = 30 * RATE

// `channels` are lists of numbers from -1 to 1. Two microphones become one.
export function makeWav(channels) {
  const length = Math.min(channels[0].length, LONGEST)
  const file = new DataView(new ArrayBuffer(44 + length * 2))
  const write = (place, letters) => [...letters].forEach((one, index) => file.setUint8(place + index, one.charCodeAt(0)))
  write(0, 'RIFF')
  file.setUint32(4, 36 + length * 2, true)
  write(8, 'WAVEfmt ')
  file.setUint32(16, 16, true) // the size of this part
  file.setUint16(20, 1, true) // plain numbers, not packed
  file.setUint16(22, 1, true) // one channel
  file.setUint32(24, RATE, true)
  file.setUint32(28, RATE * 2, true) // bytes a second
  file.setUint16(32, 2, true) // bytes for one number
  file.setUint16(34, 16, true) // and its bits
  write(36, 'data')
  file.setUint32(40, length * 2, true)
  for (let index = 0; index < length; index++) {
    const height = channels.reduce((sum, channel) => sum + channel[index], 0) / channels.length
    file.setInt16(44 + index * 2, Math.max(-1, Math.min(1, height)) * 32767, true)
  }
  return new Blob([file.buffer], { type: 'audio/wav' })
}
