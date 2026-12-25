import { useState } from 'react'

// The first yes. It places no order: it leads to a new preview with this address.
// `question` is left out where it was asked already.
export default function AskAddress({ question, city, busy, onAddress }) {
  const [address, setAddress] = useState('')

  function send(event) {
    event.preventDefault()
    onAddress(address)
  }

  return (
    <form className="address-form" onSubmit={send}>
      {question && <p>{question}</p>}
      <label className="field">
        Delivery address in {city}
        <input
          required
          maxLength={300}
          value={address}
          onChange={(event) => setAddress(event.target.value)}
        />
      </label>
      <button className="btn" disabled={busy}>Yes, use this address</button>
    </form>
  )
}
