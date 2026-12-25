import { useState } from 'react'
import Icon from '../Icon.jsx'

// The box where a person writes to Genie, on the first screen and in the chat.
export default function AskBox({ placeholder, isAnswering, busy, autoFocus = false, onSend }) {
  const [text, setText] = useState('')

  function send(event) {
    event.preventDefault()
    if (!text.trim() || isAnswering) return
    onSend(text.trim())
    setText('')
  }

  return (
    <form className="ask" onSubmit={send}>
      <input
        aria-label="Message to Genie"
        placeholder={placeholder}
        maxLength={1000}
        autoFocus={autoFocus}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <button className="send" aria-label="Send" disabled={isAnswering || busy}>
        <Icon name="send" size={20} />
      </button>
    </form>
  )
}
