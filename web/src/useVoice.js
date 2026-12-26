import { useEffect, useRef, useState } from 'react'
import { canListen } from './voice/listen.js'
import { listenUntilSilent } from './voice/untilSilent.js'

// The microphone button. onWords(text) is called again and again while the person speaks.
// onEnd(text, isFinished) is called when words were heard and the microphone is off. `isFinished`:
// they fell silent, so the message is complete. A tap on the button also ends it, but then it is not.
// `toggle` is undefined where the browser can't listen. Then there is no microphone.
export function useVoice({ language, onWords, onEnd }) {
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
    let heard = ''
    setProblem(null)
    running.current = listenUntilSilent({
      language,
      onWords: (text) => {
        heard = text
        onWords(text)
      },
      onStart: () => setIsListening(true),
      onEnd: ({ problem: newProblem, isFinished }) => {
        running.current = null
        setIsListening(false)
        setProblem(newProblem)
        if (heard) onEnd(heard, isFinished)
      },
    })
  }

  // A second tap ends the listening, and the words stay in the box.
  const toggle = () => (running.current ? running.current.stop() : start())
  return { isListening, problem, cancel, toggle: canListen ? toggle : undefined }
}
