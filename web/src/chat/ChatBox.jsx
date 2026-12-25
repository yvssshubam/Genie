import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport } from 'ai'
import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'
import Problem from '../Problem.jsx'
import Budget from './Budget.jsx'
import CartPanel from './CartPanel.jsx'
import { forTheScreen, statusLine, textOf } from './messages.js'
import Message from './Message.jsx'
import SearchForm from './SearchForm.jsx'

// While Genie answers, useChat shows the words as they come. After that the saved chat is loaded
// from the server, so what stays on the screen is always what the server knows.
export default function ChatBox({ firstPage, loadUser, onNewChat }) {
  const id = firstPage.conversation_id
  const [page, setPage] = useState(firstPage)
  const [cart, setCart] = useState(null)
  const [text, setText] = useState('')
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  const list = useRef(null)
  const content = useRef(null)
  const write = useRef(null)

  const [transport] = useState(
    () =>
      new DefaultChatTransport({
        api: '/api/chat',
        // Only the newest message is sent. The server has the others.
        prepareSendMessagesRequest: ({ messages }) => ({
          body: { conversation_id: id, text: textOf(messages.at(-1)) },
        }),
      }),
  )
  const { messages, setMessages, sendMessage, status } = useChat({
    id,
    transport,
    messages: forTheScreen(firstPage.messages),
    onData: (part) => part.type === 'data-cart' && loadCart(),
    onFinish: () => loadAll(),
    onError: (error) => setProblem(readError(error)),
  })
  const isAnswering = status === 'submitted' || status === 'streaming'
  const working = isAnswering && statusLine(messages)

  function loadCart() {
    return callServer('GET', '/api/cart').then(setCart).catch(setProblem)
  }

  function show(newPage) {
    setPage(newPage)
    setMessages(forTheScreen(newPage.messages))
  }

  async function loadAll() {
    try {
      show(await callServer('GET', '/api/chat'))
      await loadCart()
    } catch (error) {
      setProblem(error)
    }
  }

  useEffect(() => {
    callServer('GET', '/api/cart').then(setCart).catch(setProblem)
  }, [])

  // Whenever the chat grows, show its end: the newest card with its button, and the message box
  // below it. A card is loaded after its message, so watching the messages would be too early.
  useEffect(() => {
    const observer = new ResizeObserver(() => {
      list.current.scrollTop = list.current.scrollHeight
      list.current.scrollIntoView({ block: 'nearest' })
      write.current.scrollIntoView({ block: 'nearest' })
    })
    observer.observe(content.current)
    return () => observer.disconnect()
  }, [])

  function send(event) {
    event.preventDefault()
    if (!text.trim() || isAnswering) return
    say(text.trim())
    setText('')
  }

  function say(words) {
    setProblem(null)
    sendMessage({ text: words })
  }

  // The buttons on the cards. They call our server directly: no AI is involved.
  async function run(action) {
    setBusy(true)
    setProblem(null)
    try {
      await action()
    } catch (error) {
      setProblem(error)
    }
    await loadAll()
    setBusy(false)
  }

  const confirm = (messageId) =>
    run(() => callServer('POST', '/api/chat/confirm', { message_id: messageId }))

  const giveAddress = (previewId, address) =>
    run(async () => {
      await callServer('POST', `/api/previews/${previewId}/address`, { address_text: address })
      await loadUser() // a home address is saved in the profile too
    })

  const removeWish = (name) =>
    run(() => callServer('POST', '/api/chat/remove-wish', { conversation_id: id, name }))

  // `allergens` are the ones in the question on this screen, so the server never saves another one.
  const answerAllergy = (answer) =>
    run(() =>
      callServer('POST', '/api/chat/allergy', {
        conversation_id: id,
        allergens: page.allergy_question,
        answer,
      }),
    )

  const setBudget = (amount) =>
    run(() => callServer('POST', '/api/chat/budget', { conversation_id: id, amount }))

  return (
    <div className="chat">
      <section aria-label="Chat">
        <div className="messages" role="log" ref={list}>
          <div ref={content}>
            {messages.length === 0 && (
              <p className="hint">
                Say what you feel like: &quot;something spicy under 300&quot;, or name a dish.
              </p>
            )}
            {messages.map((message, index) => (
              <Message
                key={message.id}
                message={message}
                wishes={!isAnswering && index === messages.length - 1 ? page.wishes : []}
                onRemoveWish={removeWish}
                busy={busy || isAnswering}
                onConfirm={confirm}
                onAddress={giveAddress}
              />
            ))}
            {/* "Should I save it?" Only these buttons can answer it, so a tap sends no message. */}
            {!isAnswering && page.allergy_question.length > 0 && (
              <div className="choices">
                <button type="button" disabled={busy} onClick={() => answerAllergy('save')}>
                  Save to my food rules
                </button>
                <button type="button" disabled={busy} onClick={() => answerAllergy('this_chat')}>
                  Only this chat
                </button>
              </div>
            )}
            {/* The buttons below Genie's last message. A tap sends the same words as typing them. */}
            {!isAnswering && page.choices.length > 0 && (
              <div className="choices">
                {page.choices.map((label) => (
                  <button key={label} type="button" disabled={busy} onClick={() => say(label)}>
                    {label}
                  </button>
                ))}
              </div>
            )}
            {working && (
              <p className="hint" role="status">
                {working}
              </p>
            )}
          </div>
        </div>
        <Problem problem={problem} />
        <form className="write" onSubmit={send} ref={write}>
          <input
            aria-label="Message to Genie"
            placeholder="What do you feel like?"
            maxLength={1000}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button disabled={isAnswering || busy}>Send</button>
        </form>
        <p className="hint">Please don&apos;t share personal details in the chat.</p>
        {!page.ai_available && <SearchForm onCart={setCart} />}
      </section>
      <aside>
        <CartPanel cart={cart} />
        <Budget
          key={page.budget}
          budget={page.budget}
          isChatBudget={page.is_chat_budget}
          busy={busy || isAnswering}
          onSave={setBudget}
        />
        <button type="button" disabled={busy || isAnswering} onClick={onNewChat}>
          New chat
        </button>
      </aside>
    </div>
  )
}

// A refused message comes back as our server's JSON, inside the text of the error.
function readError(error) {
  try {
    const answer = JSON.parse(error.message)
    if (answer.message) return answer
  } catch {
    // Not from our server: for example, the connection broke.
  }
  return { code: 'NO_CONNECTION', message: 'Genie could not answer. Please try again.' }
}
