import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport } from 'ai'
import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'

// The chat with Twiggy. `page` is always the chat as the server saved it, so what is on the screen
// is what the server knows. useChat only sends a message and tells us what happens meanwhile.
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

  const [transport] = useState(
    () =>
      new DefaultChatTransport({
        api: '/api/chat',
        // Only the newest message is sent. The server has the others.
        prepareSendMessagesRequest: ({ messages }) => {
          const { parts, metadata } = messages.at(-1)
          return { body: { conversation_id: id, text: parts[0].text, how: metadata.how } }
        },
      }),
  )
  const { messages, sendMessage, status } = useChat({
    id,
    transport,
    onFinish: () => loadAnswer(),
    onError: (error) => setProblem(readError(error)),
  })
  const isAnswering = status === 'submitted' || status === 'streaming'

  async function loadAnswer() {
    try {
      const newPage = await callServer('GET', '/api/chat')
      if (isHere.current) await onAnswer(newPage)
    } catch (error) {
      setProblem(error)
    }
  }

  // how: 'typed', 'tapped' (a shortcut, which needs no AI) or 'spoken' (never a yes to an order).
  function say(text, how) {
    if (isAnswering || busy) return
    setProblem(null)
    sendMessage({ text, metadata: { how } })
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
    step: stepOf(messages.at(-1)),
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
  if (message?.role !== 'assistant') return null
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
