import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import CartLine from '../CartLine.jsx'
import Empty from '../Empty.jsx'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import { goTo } from '../navigation.js'
import PictureNote from '../PictureNote.jsx'
import Problem from '../Problem.jsx'

export default function Cart({ user, cart, setCart }) {
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  const [removed, setRemoved] = useState(null) // the chat allergy that was just removed

  useEffect(() => {
    callServer('GET', '/api/cart').then(setCart).catch(setProblem)
  }, [setCart])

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

  if (!cart) return problem ? <LoadProblem problem={problem} /> : <Loading />
  return (
    <div className="stack narrow">
      <h1 className="page-title">Your cart</h1>
      <Problem problem={problem} />
      <ChatAllergies
        allergies={cart.avoid_allergens}
        busy={busy}
        onRemove={(allergy) => change('/api/cart/remove-allergy', { allergy })}
      />
      <div role="status">{removed && <AfterRemoval {...removed} />}</div>
      {cart.items.length === 0 ? (
        <Empty icon="cart" title="Your cart is empty.">
          <Link className="btn" to="/">
            Ask Genie
          </Link>
          <p className="small">
            <Link to="/restaurants">Restaurants near you</Link>
          </p>
        </Empty>
      ) : (
        <>
          <p className="small">From {cart.restaurant.name}.</p>
          {cart.city_note && <p className="problem">{cart.city_note}</p>}
          {cart.items.map((item) => (
            <CartLine key={item.dish_id} item={item} />
          ))}
          {cart.allergy_note && (
            <p className="allergy-line">
              <Icon name="shield" size={19} />
              <span>{cart.allergy_note}</span>
            </p>
          )}
          <p className="total">
            <span>Total</span>
            <b>₹{cart.total}</b>
          </p>
          <div className="buttons">
            <button
              type="button"
              className="btn"
              disabled={busy || !cart.can_order}
              onClick={previewOrder}
            >
              Preview order
            </button>
            <button
              type="button"
              className="btn-second"
              disabled={busy}
              onClick={() => change('/api/cart/clear')}
            >
              Clear cart
            </button>
          </div>
          <p className="small">
            Budget: {user.profile.budget ? `₹${user.profile.budget}` : 'not set'}.{' '}
            <Link to="/food-rules">Change</Link>
          </p>
          <PictureNote />
        </>
      )}
    </div>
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

// Allergies said in the chat. After "Only this chat" they also end with that chat.
function ChatAllergies({ allergies, busy, onRemove }) {
  if (allergies.length === 0) return null
  return (
    <section className="stack-small">
      <p className="small">You said this in chat. You can remove it here:</p>
      <div className="chips">
        {allergies.map((allergy) => {
          const name = inWords(allergy)
          return (
            <button
              key={allergy}
              type="button"
              className="wish"
              disabled={busy}
              aria-label={`Remove: no ${name}`}
              onClick={() => onRemove(allergy)}
            >
              No {name}
              <Icon name="close" size={14} />
            </button>
          )
        })}
      </div>
      <p className="small">The allergies in your food rules do not change.</p>
    </section>
  )
}
