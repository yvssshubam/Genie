import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import Link from '../Link.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'

export default function Cart() {
  const [cart, setCart] = useState(null)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  const [removed, setRemoved] = useState(null) // the chat allergy that was just removed

  useEffect(() => {
    callServer('GET', '/api/cart').then(setCart).catch(setProblem)
  }, [])

  // Every change answers with the whole new cart.
  async function change(path, body) {
    setBusy(true)
    setProblem(null)
    setRemoved(null)
    try {
      const answer = await callServer('POST', path, body)
      setCart(answer)
      if (body?.allergy) {
        setRemoved({ allergy: body.allergy, stillBlocked: answer.still_in_food_rules })
      }
    } catch (error) {
      setProblem(error)
    } finally {
      setBusy(false)
    }
  }

  async function previewOrder() {
    setBusy(true)
    setProblem(null)
    try {
      const preview = await callServer('POST', '/api/previews')
      goTo(`/approve/${preview.confirmation_id}`)
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  if (!cart) return problem ? <Problem problem={problem} /> : <p>Loading...</p>
  return (
    <>
      <h1>Your cart</h1>
      <Problem problem={problem} />
      <ChatAllergies
        allergies={cart.avoid_allergens}
        busy={busy}
        onRemove={(allergy) => change('/api/cart/remove-allergy', { allergy })}
      />
      <div role="status">{removed && <AfterRemoval {...removed} />}</div>
      {cart.items.length === 0 ? (
        <p>
          Your cart is empty. <Link to="/restaurants">Restaurants near you</Link>
        </p>
      ) : (
        <>
          <p>From {cart.restaurant.name}.</p>
          {cart.city_note && <p className="problem">{cart.city_note}</p>}
          {cart.allergy_note && <p>{cart.allergy_note}</p>}
          <ul className="plain">
            {cart.items.map((item) => (
              <li key={item.dish_id} className={item.reasons.length ? 'blocked' : ''}>
                <strong>
                  {item.quantity} x {item.name}, ₹{item.line_total}
                </strong>
                {item.reasons.map((reason) => (
                  <span key={reason.code + reason.message} className="reason">
                    {reason.message}
                  </span>
                ))}
              </li>
            ))}
          </ul>
          <p>
            <strong>Total: ₹{cart.total}</strong>
          </p>
          <button type="button" disabled={busy || !cart.can_order} onClick={previewOrder}>
            Preview order
          </button>{' '}
          <button type="button" disabled={busy} onClick={() => change('/api/cart/clear')}>
            Clear cart
          </button>
        </>
      )}
    </>
  )
}

function inWords(allergy) {
  return allergy.replaceAll('_', ' ')
}

function AfterRemoval({ allergy, stillBlocked }) {
  const name = inWords(allergy)
  const start = name[0].toUpperCase() + name.slice(1)
  if (!stillBlocked) return <p>{start} is no longer blocked.</p>
  return (
    <p>
      {start} is still blocked by <Link to="/food-rules">your food rules</Link>.
    </p>
  )
}

// Allergies said in the chat. This is the only place where they can be removed.
function ChatAllergies({ allergies, busy, onRemove }) {
  if (allergies.length === 0) return null
  return (
    <section>
      <p>You said this in chat. It stays until you remove it here:</p>
      {allergies.map((allergy) => {
        const name = inWords(allergy)
        return (
          <button
            key={allergy}
            type="button"
            className="tag"
            disabled={busy}
            aria-label={`Remove: no ${name}`}
            onClick={() => onRemove(allergy)}
          >
            No {name} ✕
          </button>
        )
      })}
      <p>The allergies in your food rules do not change.</p>
    </section>
  )
}
