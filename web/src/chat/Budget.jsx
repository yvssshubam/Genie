import { useState } from 'react'

// The budget of this chat only. The one in the profile never changes here.
export default function Budget({ budget, isChatBudget, busy, onSave }) {
  const [amount, setAmount] = useState(budget ?? '')

  function save(event) {
    event.preventDefault()
    onSave(Number(amount))
  }

  return (
    <form className="card" onSubmit={save}>
      <label>
        Budget for an order, in this chat (₹)
        <input
          type="number"
          required
          min="10"
          max="100000"
          step="1"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
      </label>
      <button disabled={busy}>Set</button>{' '}
      {isChatBudget && (
        <button type="button" disabled={busy} onClick={() => onSave(null)}>
          Use my usual one
        </button>
      )}
    </form>
  )
}
