import { useEffect, useRef, useState } from 'react'
import { canHear, startListening } from './voice/startListening.js'

// The microphone button. onWords(text) is called with the words: once at the end, or again and again
// while the person speaks, when the browser itself listens (`isBrowser`).
// onEnd(text, isFinished) is called when words were heard and the microphone is off. `isFinished`:
// they fell silent, so the message is complete. A tap on the button also ends it, but then it is not.
// `isWriting`: the microphone is off, and the words are not here yet.
// `toggle` is undefined where nothing can listen. Then there is no microphone.
export function useVoice({ language, onWords, onEnd }) {
  const [isListening, setIsListening] = useState(false)
  const [isWriting, setIsWriting] = useState(false)
  const [isBrowser, setIsBrowser] = useState(false)
  const [problem, setProblem] = useState(null) // one short line, until the next try
  const running = useRef(null)

  // Forgets what is still being heard, for example when the person types instead.
  function cancel() {
    running.current?.cancel()
    running.current = null
    setIsListening(false)
    setIsWriting(false)
    setProblem(null)
  }

  useEffect(() => () => running.current?.cancel(), [])

  function start() {
    let heard = ''
    setProblem(null)
    running.current = startListening({
      language,
      onWords: (text) => {
        heard = text
        onWords(text)
      },
      onStart: () => setIsListening(true),
      onWriting: () => {
        setIsListening(false)
        setIsWriting(true)
      },
      onEnd: ({ problem: newProblem, isFinished }) => {
        running.current = null
        setIsListening(false)
        setIsWriting(false)
        setProblem(newProblem)
        if (heard) onEnd(heard, isFinished)
      },
    })
    setIsBrowser(running.current.isBrowser)
  }

  // A second tap ends the listening, and the words stay in the box.
  const toggle = () => (running.current ? running.current.stop() : start())
  return { isListening, isWriting, isBrowser, problem, cancel, toggle: canHear ? toggle : undefined }
}
