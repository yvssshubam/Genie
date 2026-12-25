import { useState } from 'react'

// The budget of this chat only. The one in the profile never changes here.
export default function Budget({ budget, isChatBudget, busy, onSave }) {
  const [isOpen, setIsOpen] = useState(false)
  const [amount, setAmount] = useState(budget ?? '')

  function save(newBudget) {
    setIsOpen(false)
    onSave(newBudget)
  }

  function send(event) {
    event.preventDefault()
    save(Number(amount))
  }

  if (!isOpen) {
    return (
      <p className="budget">
        Budget: {budget ? `₹${budget}` : 'not set'}{' '}
        <button
          type="button"
          className="link"
          aria-label="Change the budget"
          disabled={busy}
          onClick={() => setIsOpen(true)}
        >
          Change
        </button>
      </p>
    )
  }

  return (
    <form className="budget-form" onSubmit={send}>
      <label className="field">
        Budget for an order, in this chat (₹)
        <input
          type="number"
          required
          autoFocus
          min="10"
          max="100000"
          step="1"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
      </label>
      <div className="chips">
        <button className="chip" aria-pressed="true" disabled={busy}>
          Set
        </button>
        {isChatBudget && (
          <button type="button" className="chip" disabled={busy} onClick={() => save(null)}>
            Use my usual one
          </button>
        )}
        <button type="button" className="chip" onClick={() => setIsOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  )
}
