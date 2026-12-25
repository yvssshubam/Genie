import Icon, { Leaf } from './Icon.jsx'
import CartButton from './CartButton.jsx'

// The green box where the user talks to Twiggy. It is on every page of the Menu side.
//
// line          what Twiggy says now. One short line.
// question      a second line. When it is there, the box grows, the page behind it gets darker, and `choices` show
//               A long answer (over 120 letters) also makes the box grow, with smaller words
// said          the user's last message, shown above a question
// suggestions   buttons under the box: [{ label: 'Spicy', send: 'Something spicy' }]
// wishes        what Twiggy is searching for, as tags with ✕: [{ label: 'Under ₹300', onRemove }]
// hasNews       the line is an answer, for example "Added Medu Vada". Small phones hide the standing line of a slim box, but never news
// isSlim        the small box for checkout and order status
// onMic         leave it out where the browser can't listen: then there is no microphone
// words         what is in the box, typed or heard. onWords(text) is called when the person types
// onSend        onSend(text, isTap): `isTap` is true for a button, and false for what is in the box
// onShowLog     opens "Our chat so far". Leave it out while there is nothing to read
// cart          { count, total } or null. No cart button when it is empty
export default function TalkBox({
  line, question, said, choices = [], suggestions = [], wishes = [], placeholder, isSlim, hasNews,
  isListening, words, onWords, onMic, onSend, onClose, onShowLog, cart, onCart,
}) {
  const isLong = line.length > 120
  const isGrown = Boolean(question) || isLong

  function send(event) {
    event.preventDefault()
    if (words.trim()) onSend(words.trim(), false)
  }

  const classes = ['talk', isSlim && 'is-slim', isGrown && 'is-asking', isListening && 'is-listening', hasNews && 'has-news'].filter(Boolean).join(' ')
  return (
    <>
      {isGrown && <div className="talk-shade" onClick={onClose} aria-hidden="true" />}
      <section className={classes} aria-label="Talk to Twiggy">
        {cart && <CartButton place="on-talk" {...cart} onClick={onCart} />}
        <div className="talk-box">
          {isGrown ? (
            <>
              {said && <p className="talk-said">{said}</p>}
              <div className="talk-question">
                <span className="talk-leaf"><Leaf size={25} /></span>
                <h1 className={isLong ? 'is-long' : ''} aria-live="polite">
                  {line}
                  {line && question && <br />}
                  {question}
                </h1>
              </div>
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
              <p className={line.length > 44 ? 'talk-line is-long' : line.length > 29 ? 'talk-line is-medium' : 'talk-line'} aria-live="polite">
                {line}
              </p>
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
              {cart && !isSlim && <CartButton place="in-talk" {...cart} onClick={onCart} />}
            </div>
          )}
          <form className="talk-form" onSubmit={send}>
            <input
              value={words}
              onChange={(event) => onWords(event.target.value)}
              placeholder={isListening ? '' : placeholder}
              aria-label="Tell Twiggy what you feel like"
              maxLength={4000} // the server reads an allergy also from a long text, so never cut it here
            />
            {isListening && <SoundBars />}
            {onMic && (
              <button type="button" className="mic-button" onClick={onMic} aria-label={isListening ? 'Stop listening' : 'Speak to Twiggy'} title="Some browsers send the sound to their own speech service">
                <Icon name="mic" size={25} />
              </button>
            )}
            <button type="submit" className="send-button" aria-label="Send">
              <Icon name="send" size={24} />
            </button>
          </form>
          {isListening && (
            <p className="talk-foot">
              <b>Listening</b> <span>You can fix the words. Your browser may use its own speech service.</span>
            </p>
          )}
          {!isGrown && !isListening && suggestions.length > 0 && (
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
          {cart && isSlim && <CartButton place="in-talk" {...cart} onClick={onCart} />}
        </div>
      </section>
    </>
  )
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

// Everything said so far, in a drawer on the right. messages: [{ id, isUser, text }]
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
            <p key={message.id} className={message.isUser ? 'is-user' : ''}>
              {message.text}
            </p>
          ))}
        </div>
      </aside>
    </div>
  )
}
