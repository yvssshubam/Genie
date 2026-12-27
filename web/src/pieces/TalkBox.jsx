import { Fragment, useEffect, useRef, useState } from 'react'
import Icon, { Leaf } from './Icon.jsx'
import CartButton from './CartButton.jsx'
import { FoldedSteps, StepList, StepsButton } from './Steps.jsx'

const NO_STEPS = []

// The green box where the user talks to Twiggy. It is on every page of the Menu side.
//
// line          what Twiggy says now. One short line.
// question      a second line. When it is there, the box grows, the page behind it gets darker, and `choices` show
//               A long answer (over 120 letters) also makes the box grow, with smaller words
// said          the user's last message, shown above a question
// suggestions   buttons under the box: [{ label: 'Spicy', send: 'Something spicy' }]
// wishes        what Twiggy is searching for, as tags with ✕: [{ label: 'Under ₹300', onRemove }]
// hasNews       the line is an answer, for example "Added Medu Vada". Small phones hide the standing line of a slim box, but never news
// steps         what Twiggy did for this answer, or is doing now, as short lines. A new answer needs a new list: it starts folded
// isWorking     the answer is still coming: every step shows, and `line` grows sentence by sentence
// isSlim        the small box for checkout and order status
// onMic         leave it out where nothing can listen: then there is no microphone
// isWriting     the microphone is off, and the spoken words are not here yet
// isBrowserMic  the browser itself listens, and not Gnani
// voiceLine     about the spoken words, in one short line: why nothing was heard, or what to tap
// onSpeaker     switches reading aloud on and off (`isSpeakerOn`). Leave it out where the browser can't speak
// words         what is in the box, typed or heard. onWords(text) is called when the person types
// onSend        onSend(text, isTap): `isTap` is true for a button, and false for what is in the box
// onShowLog     opens "Our chat so far". Leave it out while there is nothing to read
// toSave        { line, onSave, onOnlyHere }: an allergy that the person said. It stays on every page until a tap
// onStartOver   clears the wishes and opens the first menu page. Leave it out where Genie has nothing on the page
// startOverHint one short line beside that button, for a mouse or the keyboard. Leave it out when the cart is empty
// isFirstLine   the line is the heading of the first page. It can be empty for a moment, and then it comes in softly
// offer         { icon, button, onTake }: the line is about the weather, so it has an icon, a button and the link to the weather service
// orderNews     { lines: [{ id, text }], onClose }: the newest status of an order, until the person closes it or goes on
// isBusy        an answer is coming: these small buttons wait
// cart          { count, total } or null. No cart button when it is empty
export default function TalkBox({
  line, question, said, choices = [], suggestions = [], wishes = [], placeholder, isSlim, hasNews,
  steps = NO_STEPS, isWorking,
  isListening, isWriting, isBrowserMic, voiceLine, words, onWords, onMic, isSpeakerOn, onSpeaker, onSend, onClose, onShowLog, cart, onCart,
  toSave, onStartOver, startOverHint, isFirstLine, offer, orderNews, isBusy,
}) {
  const isLong = line.length > 120
  const isGrown = Boolean(question) || isLong
  const [openSteps, setOpenSteps] = useState(null) // the list that was opened
  const isOpen = openSteps === steps
  const list = steps.length > 0 && (isWorking || isOpen) && <StepList steps={steps} isWorking={isWorking} />
  const fold = steps.length > 0 && !isWorking && (
    <StepsButton steps={steps} isOpen={isOpen} onClick={() => setOpenSteps(isOpen ? null : steps)} />
  )
  const startOverAtTheFoot = onStartOver && !isListening && (
    <StartOverButton place="in-foot" onClick={onStartOver} hint={startOverHint} isBusy={isBusy} />
  )
  const shownLine = isWorking ? <Sentences text={line} /> : line

  // A long message doesn't fit in the box. While the person speaks, its newest words show.
  const input = useRef(null)
  useEffect(() => {
    if (isListening) input.current.scrollLeft = input.current.scrollWidth
  }, [isListening, words])

  function send(event) {
    event.preventDefault()
    if (words.trim()) onSend(words.trim(), false)
  }

  const size = line.length > 44 ? 'is-long' : line.length > 29 ? 'is-medium' : ''
  const lineClasses = ['talk-line', size, isFirstLine && 'is-first', offer && 'has-icon'].filter(Boolean).join(' ')
  const classes = ['talk', isSlim && 'is-slim', isGrown && 'is-asking', isListening && 'is-listening', hasNews && 'has-news'].filter(Boolean).join(' ')
  return (
    <>
      {isGrown && <div className="talk-shade" onClick={onClose} aria-hidden="true" />}
      <section className={classes} aria-label="Talk to Twiggy">
        {cart && <CartButton place="on-talk" {...cart} onClick={onCart} />}
        <div className="talk-box">
          {orderNews && (
            <div className="talk-news">
              <div role="status">
                {orderNews.lines.map((one) => <p key={one.id}>{one.text}</p>)}
              </div>
              <button type="button" onClick={orderNews.onClose} aria-label="Hide the order status">
                <Icon name="close" size={17} />
              </button>
            </div>
          )}
          {isGrown ? (
            <>
              {said && <p className="talk-said">{said}</p>}
              {list}
              <div className="talk-question">
                <span className="talk-leaf"><Leaf size={25} /></span>
                <h1 className={isLong ? 'is-long' : ''} aria-live="polite">
                  {shownLine}
                  {line && question && <br />}
                  {question}
                </h1>
              </div>
              {fold}
              <div className="talk-choices">
                {choices.map((choice) => (
                  <button key={choice.label} className={choice.picture ? 'choice has-picture' : 'choice'} onClick={choice.onClick || (() => onSend(choice.send || choice.label, true))}>
                    {choice.picture && <img src={choice.picture} alt="" />}
                    <span>{choice.label}</span>
                  </button>
                ))}
              </div>
            </>
          ) : (
            <div className="talk-top">
              {list}
              <div className="talk-words">
                <p className={lineClasses} aria-live="polite">
                  {offer ? <><Icon name={offer.icon} size={22} /><span>{line}</span></> : shownLine}
                </p>
                {fold}
              </div>
              {offer && <WeatherOffer {...offer} hasButton={!isListening && !isWriting} isBusy={isBusy} />}
              {wishes.length > 0 && (
                <div className="wishes">
                  {wishes.map((wish) => (
                    <button key={wish.label} onClick={wish.onRemove} aria-label={`Remove ${wish.label}`}>
                      {wish.label} <Icon name="close" size={15} />
                    </button>
                  ))}
                </div>
              )}
              {onShowLog && !isSlim && (
                <button className="log-button" onClick={onShowLog} aria-label="Our chat so far">
                  <Icon name="chat" />
                </button>
              )}
              {onStartOver && <StartOverButton place="in-top" onClick={onStartOver} hint={startOverHint} isBusy={isBusy} />}
              {cart && !isSlim && <CartButton place="in-talk" {...cart} onClick={onCart} />}
            </div>
          )}
          <form className="talk-form" onSubmit={send}>
            <input
              ref={input}
              value={words}
              onChange={(event) => onWords(event.target.value)}
              placeholder={isListening ? '' : placeholder}
              aria-label="Tell Twiggy what you feel like"
              maxLength={4000} // the server reads an allergy also from a long text, so never cut it here
            />
            {isListening && <SoundBars />}
            {onSpeaker && !isListening && (
              <button type="button" className="speaker-button" onClick={onSpeaker} aria-label="Read answers aloud" aria-pressed={isSpeakerOn} title={isSpeakerOn ? 'Reading aloud is on' : 'Reading aloud is off'}>
                <Icon name={isSpeakerOn ? 'speaker' : 'silent'} size={22} />
              </button>
            )}
            {onMic && (
              <button type="button" className="mic-button" onClick={onMic} disabled={isWriting} aria-label={isListening ? 'Stop listening' : 'Speak to Twiggy'} title="A speech service writes down what you say">
                <Icon name="mic" size={25} />
              </button>
            )}
            <button type="submit" className="send-button" aria-label="Send">
              <Icon name="send" size={24} />
            </button>
          </form>
          {isListening && (
            <p className="talk-foot">
              <b>Listening</b> <span>I send it when you stop. Tap the mic to keep it here. {isBrowserMic ? 'Your browser may use its own speech service.' : 'Gnani writes down your words.'}</span>
            </p>
          )}
          {isWriting && (
            <p className="talk-foot" role="status">
              <b>Got it</b>
            </p>
          )}
          {voiceLine && (
            <p className="talk-foot" role="status">
              {voiceLine}
            </p>
          )}
          {!isGrown && !isListening && !isWriting && suggestions.length > 0 && (
            <div className="suggestions">
              {wishes.map((wish) => (
                <button key={wish.label} className="suggestion-wish" onClick={wish.onRemove} aria-label={`Remove ${wish.label}`}>
                  {wish.label} ×
                </button>
              ))}
              {suggestions.map((item) => (
                <button key={item.label} onClick={item.onClick || (() => onSend(item.send || item.label, true))}>
                  {item.label}
                </button>
              ))}
            </div>
          )}
          {toSave && (
            <div className="talk-save" role="group" aria-label="Save this allergy?">
              <p>{toSave.line}</p>
              {startOverAtTheFoot}
              <button onClick={toSave.onSave} disabled={isBusy}>Save to my food rules</button>
              <button onClick={toSave.onOnlyHere} disabled={isBusy}>Only this chat</button>
            </div>
          )}
          {!toSave && startOverAtTheFoot}
          {cart && isSlim && <CartButton place="in-talk" {...cart} onClick={onCart} />}
        </div>
      </section>
    </>
  )
}

// In the first line of the box on a laptop, and at its foot on a phone and in a grown box. There it
// shares a row with "Save this?", so that the box stays low. The styles decide when the hint shows.
// A screen reader reads it after the name of the button.
function StartOverButton({ place, onClick, hint, isBusy }) {
  const hintId = `start-over-hint-${place}`
  return (
    <button type="button" className={`start-over ${place}`} onClick={onClick} disabled={isBusy} aria-label="Start over" aria-describedby={hint && hintId}>
      <Icon name="again" size={16} /> Start over
      {hint && <span id={hintId} className="start-over-hint">{hint}</span>}
    </button>
  )
}

// It belongs to the line. The link is the credit that the licence of the weather data asks for, so it
// stays as long as the line does. The button waits while the microphone is on.
function WeatherOffer({ button, onTake, hasButton, isBusy }) {
  return (
    <div className="talk-offer">
      <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">
        Weather by <span>Open-Meteo.com</span>
      </a>
      {hasButton && <button type="button" onClick={onTake} disabled={isBusy}>{button}</button>}
    </div>
  )
}

// The server sends whole sentences, so each one can come in softly.
function Sentences({ text }) {
  return text.split(/(?<=[.?!])\s+/).map((sentence, index) => (
    <span key={index} className="sentence">
      {sentence}{' '}
    </span>
  ))
}

// Laptops show the first 13 bars
function SoundBars() {
  const heights = [10, 18, 30, 22, 36, 26, 14, 28, 38, 24, 32, 16, 24, 40, 30, 18, 36, 26, 14, 20, 10]
  return (
    <span className="sound-bars" aria-hidden="true">
      {heights.map((height, index) => (
        <i key={index} style={{ height, animationDelay: `${index * 45}ms` }} />
      ))}
    </span>
  )
}

// Everything said so far, in a drawer on the right. messages: [{ id, isUser, text, steps }]
export function ChatLog({ messages, onClose }) {
  return (
    <div className="log-shade">
      <aside className="log" role="dialog" aria-modal="true" aria-label="Our chat so far">
        <div className="log-top">
          <h2>Our chat so far</h2>
          <button onClick={onClose} aria-label="Close" autoFocus>
            <Icon name="close" size={21} />
          </button>
        </div>
        <div className="log-messages">
          {messages.map((message) => (
            <Fragment key={message.id}>
              <p className={message.isUser ? 'is-user' : ''}>{message.text}</p>
              {message.steps?.length > 0 && <FoldedSteps steps={message.steps} />}
            </Fragment>
          ))}
        </div>
      </aside>
    </div>
  )
}
