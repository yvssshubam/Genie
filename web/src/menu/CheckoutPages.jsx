import { useState } from 'react'
import { goTo } from '../navigation.js'
import { MoreDishes, OrderDishes, OrderSummary } from '../pieces/Checkout.jsx'
import { Field } from '../pieces/FoodRules.jsx'
import Icon from '../pieces/Icon.jsx'
import { clock, inMinutes } from '../times.js'
import { dishForThePage } from './menuPages.jsx'

const EMPTY = { isTogether: true, isWhole: true, left: null, right: null }

// The two pages of the order. On a phone they are one, with more dishes on the page after it.
export function checkoutPages({ checkout, shown, twiggy, user, allergies, onAdd, onShowMore, onBack, onPlaced, onAskedAgain }) {
  if (!shown) return EMPTY // it comes in a moment
  const { cart, preview, message, problem, isChecking } = shown
  const more = shown.more.map((dish) => dishForThePage(dish))
  const order = isChecking ? whileChecking(shown) : preview ? fromPreview(shown) : fromCart(cart)
  const setQuantity = (line, quantity) => twiggy.run(() => checkout.setQuantity(line, quantity))

  const place = async () => {
    const placed = await checkout.place(twiggy.page)
    if (placed.orderId) onPlaced(placed.orderId, placed.chat)
    else if (placed.chat) onAskedAgain(placed.chat)
  }

  let right
  if (problem) {
    right = <CantOrder problem={problem} onRemove={(id) => setQuantity({ dish: { id } }, 0)}>{allergies}</CantOrder>
  } else if (!preview) {
    right = null // it is being checked
  } else if (preview.question) {
    right = (
      <AskAddress
        key={preview.confirmation_id}
        preview={preview}
        busy={twiggy.busy || isChecking}
        onAddress={(address) => twiggy.run(() => checkout.giveAddress(address))}
      />
    )
  } else {
    right = (
      <OrderSummary
        order={{ ...order, budgetLine: secondQuestion(order, message) }}
        more={more}
        isPlacing={checkout.isPlacing}
        isChecking={isChecking}
        onChangeAddress={() =>
          preview.city === user.profile.city ? goTo('/address') : twiggy.run(checkout.askForAnotherAddress)
        }
        onPlace={() => twiggy.run(place)}
        onShowMore={onShowMore}
      >
        {allergies}
      </OrderSummary>
    )
  }
  return {
    isTogether: true,
    isWhole: true,
    left: (
      <OrderDishes
        order={order}
        more={more}
        onLess={(line) => setQuantity(line, line.quantity - 1)}
        onMore={(line) => setQuantity(line, line.quantity + 1)}
        onAdd={onAdd}
      />
    ),
    right,
    phoneNext: more.length > 0 && !problem && !preview?.question && (
      <MoreDishes restaurant={order.restaurant} dishes={more} onAdd={onAdd} onBack={onBack} />
    ),
  }
}

// Why the price is asked for a second time. In the chat, only after the first yes, and then in the
// chat's own words: its budget can be another one than the saved budget.
function secondQuestion(order, message) {
  if (!message) return order.budgetLine
  return message.asksAgain ? message.why || order.budgetLine : ''
}

function fromPreview({ cart, preview }) {
  const minutesOf = (dishId) =>
    cart.items.find((item) => item.dish_id === dishId)?.eta_minutes ?? preview.eta_minutes
  return {
    restaurant: preview.restaurant_name,
    cuisine: cart.restaurant?.cuisine,
    minutes: preview.eta_minutes,
    arrivesAt: clock(inMinutes(preview.eta_minutes)),
    address: `${preview.address_text}, ${preview.city}`,
    allergyLine: preview.notes.join(' '),
    lines: preview.items.map((item) => ({
      dish: { id: item.dish_id, name: item.name, spice: item.spice_level, minutes: minutesOf(item.dish_id) },
      quantity: item.quantity,
      price: item.line_total,
    })),
    total: preview.total,
    budgetLine: preview.approval.reasons.map((reason) => reason.message).join(' '),
  }
}

function fromCart(cart) {
  return {
    restaurant: cart.restaurant.name,
    cuisine: cart.restaurant.cuisine,
    minutes: Math.max(...cart.items.map((item) => item.eta_minutes)),
    lines: cart.items.map((item) => ({
      dish: { id: item.dish_id, name: item.name, spice: item.spice_level, minutes: item.eta_minutes },
      quantity: item.quantity,
      price: item.line_total,
    })),
    total: cart.total,
  }
}

// The new cart is known, and its preview is not here yet. Nothing about the dishes comes from the old
// preview: only the address and the time.
function whileChecking({ cart, preview }) {
  return { ...(preview && fromPreview({ cart, preview })), ...fromCart(cart), allergyLine: cart.allergy_note ?? '', budgetLine: '' }
}

// Something in the cart doesn't fit any more: a new allergy, a closed restaurant, a sold out dish.
function CantOrder({ problem, onRemove, children }) {
  return (
    <div className="order-summary order-form">
      <h2 className="page-title">This can’t be ordered</h2>
      {(problem.blocked_dishes ?? []).map((dish) => (
        <div key={dish.dish_id} className="blocked-line">
          <p>
            <b>{dish.name}</b>
            <br />
            {dish.reasons.map((reason) => reason.message).join(' ')}
          </p>
          <button className="add-quiet" onClick={() => onRemove(dish.dish_id)}>
            Take it out
          </button>
        </div>
      ))}
      {!problem.blocked_dishes && <p className="warning">{problem.message}</p>}
      {children}
    </div>
  )
}

// The address goes straight to our server. It is never a chat message, so no AI reads it.
function AskAddress({ preview, busy, onAddress }) {
  const [address, setAddress] = useState('')
  return (
    <form
      className="order-summary order-form"
      onSubmit={(event) => {
        event.preventDefault()
        onAddress(address)
      }}
    >
      <h2 className="page-title">{preview.question}</h2>
      <Field
        label={`Address in ${preview.city}`}
        autoComplete="street-address"
        required
        maxLength={300}
        value={address}
        onChange={setAddress}
      />
      {preview.notes.map((note) => (
        <p key={note} className="fact">
          <Icon name="shield" size={21} /> <span>{note}</span>
        </p>
      ))}
      <button className="main-button" disabled={busy}>
        Use this address
      </button>
    </form>
  )
}
