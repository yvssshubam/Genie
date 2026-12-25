import { useEffect, useRef, useState } from 'react'

// Speech to text with the browser's own feature, so it is free. Not every browser has it, and some
// send the sound to their own speech service.
const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition

const PROBLEMS = {
  'not-allowed': 'I can’t hear you: the microphone is blocked in this browser.',
  'service-not-allowed': 'I can’t hear you: the microphone is blocked in this browser.',
  'audio-capture': 'I found no microphone. You can type instead.',
  'no-speech': 'I didn’t hear anything. Try again, or type.',
  network: 'Your browser’s speech service doesn’t answer. You can type instead.',
}

// onWords(text) is called again and again while the person speaks. Nothing is ever sent by itself.
// `toggle` is undefined where the browser can't listen. Then there is no microphone.
export function useVoice({ onWords, onProblem }) {
  const [isListening, setIsListening] = useState(false)
  const running = useRef(null)

  // Forgets what is still being heard, for example when the person types instead.
  function cancel() {
    const recognition = running.current
    running.current = null
    setIsListening(false)
    recognition?.abort()
  }

  useEffect(
    () => () => {
      running.current?.abort()
      running.current = null
    },
    [],
  )

  function start() {
    const recognition = new Recognition()
    const isCurrent = () => running.current === recognition
    recognition.lang = 'en-IN'
    recognition.interimResults = true
    recognition.onresult = (event) => {
      if (isCurrent()) onWords([...event.results].map((result) => result[0].transcript).join(''))
    }
    recognition.onerror = ({ error }) => {
      if (isCurrent() && PROBLEMS[error]) onProblem({ code: 'VOICE', message: PROBLEMS[error] })
    }
    recognition.onend = () => {
      if (!isCurrent()) return
      running.current = null
      setIsListening(false)
    }
    running.current = recognition
    setIsListening(true)
    recognition.start()
  }

  // A second tap ends the listening, and the words stay in the box.
  const toggle = () => (isListening ? running.current?.stop() : start())
  return { isListening, cancel, toggle: Recognition ? toggle : undefined }
}
