import CartLine from '../CartLine.jsx'
import { chatAllergyLine } from '../cartWords.js'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'

// The live cart beside the chat, on a laptop. It only shows: changes are made in the chat or on
// the cart page. `isMainStep` is false while an order card with its own button is on the screen.
export default function CartPanel({ cart, isMainStep }) {
  return (
    <>
      <h2 className="section-title">Your cart</h2>
      {!cart && <p className="small">Loading...</p>}
      {cart?.items.length === 0 && <p className="small">Your cart is empty.</p>}
      {cart?.items.length > 0 && (
        <>
          <p className="small">From {cart.restaurant.name}.</p>
          {cart.items.map((item) => (
            <CartLine key={item.dish_id} item={item} />
          ))}
          <p className="total">
            <span>Total</span>
            <b>₹{cart.total}</b>
          </p>
        </>
      )}
      <ChatAllergies cart={cart} />
      <Link className={isMainStep && cart?.items.length ? 'btn' : 'btn-second'} to="/cart">
        Open the cart
      </Link>
    </>
  )
}

export function ChatAllergies({ cart }) {
  return cart?.avoid_allergens.map((name) => (
    <p key={name} className="allergy-line">
      <Icon name="shield" size={19} />
      {chatAllergyLine(name)}
    </p>
  ))
}
