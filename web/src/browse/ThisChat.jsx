import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { useForm } from '../cover/useForm.js'
import { Field } from '../pieces/FoodRules.jsx'
import ChatAllergies, { afterRemoving } from './ChatAllergies.jsx'
import { Problem } from './PlainPage.jsx'

// What counts only in the open chat: its budget, and allergies that were said in it.
// A new `savedBudget` counts for this chat too, so the chat is read again.
export default function ThisChat({ cart, choices, loadCart, savedBudget }) {
  const [chat, setChat] = useState(null)
  const [budget, setBudget] = useState('')
  const [said, setSaid] = useState('')
  const form = useForm(() => saveBudget(Number(budget)))

  const show = (newChat) => {
    setChat(newChat)
    setBudget(String(newChat.budget ?? ''))
  }
  useEffect(() => {
    callServer('GET', '/api/chat').then(show).catch(() => {})
  }, [savedBudget])

  async function saveBudget(amount) {
    show(await callServer('POST', '/api/chat/budget', { conversation_id: chat.conversation_id, amount }))
    setSaid(amount ? 'Saved for this chat.' : 'Your usual budget counts again.')
  }

  const removeAllergy = (allergy) =>
    form.run(async () => {
      const newCart = await callServer('POST', '/api/cart/remove-allergy', { allergy })
      await loadCart()
      setSaid(afterRemoving(newCart))
    })

  const startAgain = () =>
    form.run(async () => {
      show(await callServer('POST', '/api/chat/new'))
      await loadCart()
      setSaid('Your chat is empty now. Your cart is as it was.')
    })

  if (!chat) return null
  return (
    <section className="plain-form plain-section">
      <h2>This chat</h2>
      <ChatAllergies names={cart?.avoid_allergens ?? []} choices={choices} onRemove={removeAllergy} />
      <form className="one-line-form" onSubmit={form.onSubmit}>
        <Field
          label="Budget for this chat, ₹"
          type="number"
          min="10"
          max="100000"
          required
          value={budget}
          onChange={setBudget}
        />
        <button className="add-quiet" disabled={form.busy}>
          Set
        </button>
        {chat.is_chat_budget && (
          <button type="button" className="add-quiet" onClick={() => form.run(() => saveBudget(null))}>
            Usual
          </button>
        )}
      </form>
      <button className="second-button" disabled={form.busy || chat.messages.length === 0} onClick={startAgain}>
        Start a new chat
      </button>
      <Problem problem={form.problem} />
      <p className="small" role="status">
        {said}
      </p>
    </section>
  )
}
