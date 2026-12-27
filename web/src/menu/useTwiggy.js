import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'
import { liveAnswer } from '../chat/pageFromChat.js'
import { keepTrying } from '../keepTrying.js'

// The AI library, loaded with the first letter that someone types, or the first tap.
export const loadTalk = () => import('./talk.js')

const NOTHING_YET = { steps: [], line: '' }

// The chat with Twiggy. `page` is always the chat as the server saved it, so what is on the screen
// is what the server knows. talk.js only sends a message and tells us what happens meanwhile.
//
// onAnswer(newPage) is called when a new answer is saved. It shows the new page with setPage.
// onStart() is called for each new message, and for each button that changes something.
// onSay() is called for each new message only, typed, tapped or spoken.
// onCart() is called when the cart may be another one, while Genie works.
// onLost() is called after an error: something may have changed, and we didn't hear of it.
export function useTwiggy({ firstPage, onAnswer, onStart, onSay, onCart, onLost }) {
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
      const newPage = await keepTrying(() => callServer('GET', '/api/chat'), { times: 3 })
      if (isHere.current) await onAnswer(newPage)
    } catch (error) {
      onLost()
      setProblem(error)
    }
  }

  // how: 'typed', 'tapped' (a shortcut, which needs no AI) or 'spoken' (never a yes to an order).
  async function say(text, how) {
    if (isAnswering || busy) return
    onStart()
    onSay()
    setProblem(null)
    setLive({ ...NOTHING_YET, said: text })
    setIsAnswering(true)
    try {
      const { talk } = await loadTalk()
      const onMessage = (message) => setLive({ ...liveAnswer(message), said: text })
      await talk({ conversationId: id, text, how, onMessage, onCart })
      await loadAnswer()
    } catch (error) {
      onLost()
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
      onLost()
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
