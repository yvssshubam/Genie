import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport } from 'ai'
import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'
import { CartIcon } from '../CartButton.jsx'
import { cartLabel } from '../cartWords.js'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import { goTo, usePath } from '../navigation.js'
import Problem from '../Problem.jsx'
import TopBar from '../TopBar.jsx'
import { useIsWide } from '../useIsWide.js'
import AskBox from './AskBox.jsx'
import Budget from './Budget.jsx'
import CartPanel, { ChatAllergies } from './CartPanel.jsx'
import GenieHome from './GenieHome.jsx'
import { forTheScreen, statusLine, textOf, waitsForDishes } from './messages.js'
import Message from './Message.jsx'
import SearchForm from './SearchForm.jsx'

// While Genie answers, useChat shows the words as they come. After that the saved chat is loaded
// from the server, so what stays on the screen is always what the server knows.
export default function ChatBox({
  firstPage,
  user,
  choices,
  cart,
  setCart,
  loadCart,
  loadUser,
  onNewChat,
}) {
  const id = firstPage.conversation_id
  const [page, setPage] = useState(firstPage)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  const [isTyping, setIsTyping] = useState(false) // the first message was typed, not tapped
  const isWide = useIsWide()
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
    onData: (part) => part.type === 'data-cart' && loadCart().catch(setProblem),
    onFinish: () => loadAll(),
    onError: (error) => setProblem(readError(error)),
  })
  const isAnswering = status === 'submitted' || status === 'streaming'
  const working = isAnswering && statusLine(messages)
  const isEmpty = messages.length === 0
  const path = usePath()
  const showsHome = isEmpty || path === '/' // the first page shows the pictures, also in an open chat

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

  // Whenever the chat grows, show what is new. An order: its end, where the button is. Anything
  // else: from the person's last message on, so the best dish is seen first, also on a phone.
  // A card is loaded after its message, so watching the messages would be too early.
  useEffect(() => {
    if (showsHome) return // the first screen has no list
    const observer = new ResizeObserver(() => {
      const [before, newest] = [...content.current.querySelectorAll('[data-message]')].slice(-2)
      if (newest?.querySelector('.order')) {
        list.current.scrollTop = list.current.scrollHeight
      } else {
        const start = newest && !before.matches('.said') ? newest : before
        const distance = start.getBoundingClientRect().top - list.current.getBoundingClientRect().top
        list.current.scrollTop += distance - 18
      }
      write.current.scrollIntoView({ block: 'nearest' })
    })
    observer.observe(content.current)
    return () => observer.disconnect()
  }, [showsHome])

  function say(words) {
    setProblem(null)
    if (showsHome) goTo('/chat')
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

  const budget = (
    <Budget
      key={page.budget}
      budget={page.budget}
      isChatBudget={page.is_chat_budget}
      busy={busy || isAnswering}
      onSave={setBudget}
    />
  )
  const search = !page.ai_available && <SearchForm title="Search yourself" onCart={setCart} />

  if (showsHome) {
    return (
      <GenieHome
        user={user}
        choices={choices}
        cart={cart}
        offered={isEmpty ? page.choices : []}
        busy={busy || isAnswering}
        onTap={say}
        onAsk={(words) => {
          setIsTyping(true)
          say(words)
        }}
      >
        <Problem problem={problem} />
        {budget}
        {!isEmpty && (
          <div className="chips open-chat">
            <Link className="btn" to="/chat">
              Go on with your chat
            </Link>
            <button
              type="button"
              className="btn-second"
              disabled={busy || isAnswering}
              onClick={onNewChat}
            >
              Start over
            </button>
          </div>
        )}
        {search}
      </GenieHome>
    )
  }

  const cartCount = cart?.item_count ?? 0
  const newChat = (
    <button type="button" className="plain" disabled={busy || isAnswering} onClick={onNewChat}>
      Start over
    </button>
  )
  return (
    <div className="genie-page">
      <TopBar user={user} cartCount={cartCount} />
      <header className="genie-bar">
        <Link className="icon-button" to="/" aria-label="Back to home">
          <Icon name="back" size={21} />
        </Link>
        <span className="genie-mark">
          <img src="/twiggy-leaf-mango.svg" alt="" />
        </span>
        <h1>Genie</h1>
        {newChat}
        <Link className="icon-button" to="/cart" aria-label={cartLabel(cartCount)}>
          <CartIcon count={cartCount} />
        </Link>
      </header>
      <div className="genie-main">
        <main className="chat">
          {isWide && <h1 className="sr-only">Genie</h1>}
          <div className="messages" ref={list}>
            <div className="message-list" role="log" ref={content}>
              {messages.map((message, index) => (
                <Message
                  key={message.id}
                  message={message}
                  asksToSave={index === messages.length - 1 && page.allergy_question.length > 0}
                  busy={busy || isAnswering}
                  onConfirm={confirm}
                  onAddress={giveAddress}
                />
              ))}
              {/* "Should I save it?" Only these buttons can answer it, so a tap sends no message. */}
              {!isAnswering && page.allergy_question.length > 0 && (
                <Chips
                  labels={['Save to my food rules', 'Only this chat']}
                  busy={busy}
                  onTap={(label) => answerAllergy(label === 'Only this chat' ? 'this_chat' : 'save')}
                />
              )}
              {/* The buttons below Genie's last message. A tap sends the same words as typing them. */}
              {!isAnswering && page.choices.length > 0 && (
                <Chips labels={page.choices} busy={busy} onTap={say} />
              )}
              {working && (
                <p className="step" role="status">
                  {working}
                </p>
              )}
              {isAnswering && waitsForDishes(messages) && <Waiting />}
            </div>
            {search}
            {!isWide && <ChatAllergies cart={cart} />}
            <p className="small">
              Please don&apos;t share personal details in the chat. Pictures show the type of dish,
              not the restaurant&apos;s own food.
            </p>
          </div>
          <Problem problem={problem} />
          <div className="write" ref={write}>
            <div className="write-row">
              {!isAnswering &&
                page.wishes.map((wish) => (
                  <button
                    key={wish.name}
                    type="button"
                    className="wish"
                    disabled={busy}
                    aria-label={`Remove: ${wish.label}`}
                    onClick={() => removeWish(wish.name)}
                  >
                    {wish.label}
                    <Icon name="close" size={14} />
                  </button>
                ))}
              {!isWide && budget}
            </div>
            <AskBox
              placeholder="What do you feel like?"
              isAnswering={isAnswering}
              busy={busy}
              autoFocus={isTyping}
              onSend={say}
            />
          </div>
        </main>
        {isWide && (
          <aside className="side-cart" aria-label="Your cart">
            <CartPanel cart={cart} isMainStep={!messages.at(-1).metadata?.preview_id} />
            {budget}
            {newChat}
          </aside>
        )}
      </div>
    </div>
  )
}

function Chips({ labels, busy, onTap }) {
  return (
    <div className="chips">
      {labels.map((label) => (
        <button key={label} type="button" className="chip" disabled={busy} onClick={() => onTap(label)}>
          {label}
        </button>
      ))}
    </div>
  )
}

// Grey boxes in the place of the three dishes, while the menus are searched.
function Waiting() {
  return (
    <div className="picks" aria-hidden="true">
      {[1, 2, 3].map((number) => (
        <div key={number} className="wait wait-dish" />
      ))}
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
