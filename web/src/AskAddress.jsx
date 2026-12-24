import { useState } from 'react'

// The first yes. It places no order: it leads to a new preview with this address.
export default function AskAddress({ question, city, busy, onAddress }) {
  const [address, setAddress] = useState('')

  function send(event) {
    event.preventDefault()
    onAddress(address)
  }

  return (
    <form onSubmit={send}>
      <p>{question}</p>
      <label>
        Delivery address in {city}
        <input
          required
          maxLength={300}
          value={address}
          onChange={(event) => setAddress(event.target.value)}
        />
      </label>
      <button disabled={busy}>Yes, use this address</button>
    </form>
  )
}
