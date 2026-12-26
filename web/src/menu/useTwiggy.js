import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'
import { liveAnswer } from '../chat/pageFromChat.js'

// The AI library, loaded with the first letter that someone types, or the first tap.
export const loadTalk = () => import('./talk.js')

const NOTHING_YET = { steps: [], line: '' }

// The chat with Twiggy. `page` is always the chat as the server saved it, so what is on the screen
// is what the server knows. talk.js only sends a message and tells us what happens meanwhile.
//
// onAnswer(newPage) is called when a new answer is saved. It shows the new page with setPage.
// onStart() is called for each new message, and for each button that changes something.
// onCart() is called when the cart may be another one: while Genie works, and when an answer broke off.
export function useTwiggy({ firstPage, onAnswer, onStart, onCart }) {
  const [page, setPage] = useState(firstPage)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  const id = page.conversation_id
  const isHere = useRef(true)
  useEffect(() => {
    isHere.current = true
    return () => {
      isHere.current = false
    }
  }, [])

  const [isAnswering, setIsAnswering] = useState(false)
  const [live, setLive] = useState(NOTHING_YET) // the answer so far: { said, steps, line }

  async function loadAnswer() {
    try {
      const newPage = await callServer('GET', '/api/chat')
      if (isHere.current) await onAnswer(newPage)
    } catch (error) {
      setProblem(error)
    }
  }

  // how: 'typed', 'tapped' (a shortcut, which needs no AI) or 'spoken' (never a yes to an order).
  async function say(text, how) {
    if (isAnswering || busy) return
    onStart()
    setProblem(null)
    setLive({ ...NOTHING_YET, said: text })
    setIsAnswering(true)
    try {
      const { talk } = await loadTalk()
      const onMessage = (message) => setLive({ ...liveAnswer(message), said: text })
      await talk({ conversationId: id, text, how, onMessage, onCart })
      await loadAnswer()
    } catch (error) {
      onCart()
      setProblem(readError(error))
    }
    setIsAnswering(false)
  }

  // A button that calls our server directly: no AI is involved. The chat may be new after it.
  async function run(action) {
    if (busy) return
    onStart()
    setBusy(true)
    setProblem(null)
    try {
      await action()
    } catch (error) {
      setProblem(error)
    }
    setBusy(false)
  }

  const runInChat = (path, body) =>
    run(async () => onAnswer(await callServer('POST', path, { conversation_id: id, ...body })))

  return {
    page,
    setPage,
    problem,
    setProblem,
    busy,
    isAnswering,
    live,
    say,
    run,
    removeWish: (name) => runInChat('/api/chat/remove-wish', { name }),
    // Only the allergens of the question on this screen, so the server never saves another one.
    answerAllergy: (answer) =>
      runInChat('/api/chat/allergy', { allergens: page.allergy_question, answer }),
  }
}

// A refused message comes back as our server's JSON, inside the text of the error.
function readError(error) {
  try {
    const answer = JSON.parse(error.message)
    if (answer.message) return answer
  } catch {
    // Not from our server: for example, the connection broke.
  }
  return { code: 'NO_CONNECTION', message: 'I couldn’t answer. Please try again.' }
}
