import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'

// The AI library, loaded with the first letter that someone types, or the first tap.
export const loadTalk = () => import('./talk.js')

// The chat with Twiggy. `page` is always the chat as the server saved it, so what is on the screen
// is what the server knows. talk.js only sends a message and tells us what happens meanwhile.
//
// onAnswer(newPage) is called when a new answer is saved. It shows the new page with setPage.
export function useTwiggy({ firstPage, onAnswer }) {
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
  const [step, setStep] = useState(null)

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
    setProblem(null)
    setStep(null)
    setIsAnswering(true)
    try {
      const { talk } = await loadTalk()
      await talk({ conversationId: id, text, how, onMessage: (message) => setStep(stepOf(message)) })
      await loadAnswer()
    } catch (error) {
      setProblem(readError(error))
    }
    setIsAnswering(false)
  }

  // A button that calls our server directly: no AI is involved. The chat may be new after it.
  async function run(action) {
    if (busy) return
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
    step,
    say,
    run,
    removeWish: (name) => runInChat('/api/chat/remove-wish', { name }),
    // Only the allergens of the question on this screen, so the server never saves another one.
    answerAllergy: (answer) =>
      runInChat('/api/chat/allergy', { allergens: page.allergy_question, answer }),
  }
}

// What Twiggy is doing now, from the server, such as "Found 12 dishes".
function stepOf(message) {
  return message.parts.filter((part) => part.type === 'data-step').at(-1)?.data.line ?? null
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
