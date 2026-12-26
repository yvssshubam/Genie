import { useEffect, useRef, useState } from 'react'
import { canListen, listen } from './voice/listen.js'

// The microphone button. onWords(text) is called again and again while the person speaks. Nothing
// is ever sent by itself.
// `toggle` is undefined where the browser can't listen. Then there is no microphone.
export function useVoice({ language, onWords }) {
  const [isListening, setIsListening] = useState(false)
  const [problem, setProblem] = useState(null) // one short line, until the next try
  const running = useRef(null)

  // Forgets what is still being heard, for example when the person types instead.
  function cancel() {
    running.current?.cancel()
    running.current = null
    setIsListening(false)
    setProblem(null)
  }

  useEffect(() => () => running.current?.cancel(), [])

  function start() {
    setProblem(null)
    running.current = listen({
      language,
      onWords,
      onStart: () => setIsListening(true),
      onEnd: (newProblem) => {
        running.current = null
        setIsListening(false)
        setProblem(newProblem)
      },
    })
  }

  // A second tap ends the listening, and the words stay in the box.
  const toggle = () => (running.current ? running.current.stop() : start())
  return { isListening, problem, cancel, toggle: canListen ? toggle : undefined }
}
