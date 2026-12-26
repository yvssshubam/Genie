// Records the microphone. The sound stays in the memory of this page until it is sent.
import { loudnessOf, makeEar } from './loudness.js'
import { BLOCKED, NO_ANSWER, NO_MICROPHONE } from './problems.js'
import { makeWav, RATE } from './wav.js'

export const canRecord = Boolean(
  window.navigator?.mediaDevices?.getUserMedia &&
  window.MediaRecorder && window.AudioContext && window.OfflineAudioContext,
)

const LONGEST = 29_000 // milliseconds. Gnani takes 30 seconds, and a recorder is not exact
const LOOK_EVERY = 50
const PROBLEMS = {
  NotAllowedError: BLOCKED,
  SecurityError: BLOCKED,
  NotFoundError: NO_MICROPHONE,
}

// Records until it is stopped, or until it is full.
//   onStart()   the microphone is on now. Before that, the browser may ask for permission
//   onSound()   somebody is speaking: again and again, as long as they do
//   onStop()    the microphone is off, and the sound is made ready
//   onEnd({ clip, problem, isFull })   always the last call. `clip` is a WAV file, or null
// Gives { stop, cancel }. After cancel() nothing is called any more.
export function record({ onStart, onSound, onStop, onEnd }) {
  let context, stream, recorder, watching, longest
  let isFull = false
  let isOver = false

  function close() {
    clearInterval(watching)
    clearTimeout(longest)
    stream?.getTracks().forEach((track) => track.stop())
    context?.close().catch(() => {})
    stream = context = null
  }

  function end(answer) {
    if (isOver) return
    isOver = true
    close()
    onEnd({ clip: null, problem: null, isFull, ...answer })
  }

  async function start() {
    context = new AudioContext() // first of all: an iPhone allows it only during the tap
    stream = await window.navigator.mediaDevices.getUserMedia({ audio: true })
    if (isOver) return close() // stopped while the browser asked for permission
    recorder = new MediaRecorder(stream)
    const parts = []
    recorder.ondataavailable = ({ data }) => parts.push(data)
    recorder.onstop = () => finish(new Blob(parts, { type: recorder.mimeType })).catch(fail)
    await context.resume()
    if (isOver) return close()
    recorder.start()
    watch()
    longest = setTimeout(() => {
      isFull = true
      stop()
    }, LONGEST)
    onStart()
  }

  function watch() {
    const analyser = context.createAnalyser() // it shows the newest piece of the sound wave
    const wave = new Float32Array(analyser.fftSize)
    const hearsSpeech = makeEar()
    context.createMediaStreamSource(stream).connect(analyser)
    watching = setInterval(() => {
      analyser.getFloatTimeDomainData(wave)
      if (hearsSpeech(loudnessOf(wave))) onSound()
    }, LOOK_EVERY)
  }

  // Browsers record WebM or MP4, and Gnani doesn't take WebM. The browser itself can read both.
  async function finish(recorded) {
    if (isOver) return
    close()
    onStop()
    const sound = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await recorded.arrayBuffer())
    const channels = Array.from({ length: sound.numberOfChannels }, (_, index) => sound.getChannelData(index))
    end({ clip: makeWav(channels) })
  }

  function stop() {
    if (!recorder) return end({}) // it was not on yet
    if (recorder.state !== 'inactive') recorder.stop()
  }

  const fail = (error) => end({ problem: PROBLEMS[error.name] ?? NO_ANSWER })
  start().catch(fail)
  return {
    stop,
    cancel() {
      isOver = true
      if (recorder && recorder.state !== 'inactive') recorder.stop()
      close()
    },
  }
}
