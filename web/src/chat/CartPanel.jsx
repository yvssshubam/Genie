import Link from '../Link.jsx'
import OrderLines from '../OrderLines.jsx'

// The live cart beside the chat. It only shows: changes are made in the chat or on the cart page.
export default function CartPanel({ cart }) {
  return (
    <section aria-label="Your cart" className="card">
      <strong>Your cart</strong>
      {!cart && <p>Loading...</p>}
      {cart?.items.length === 0 && <p>Your cart is empty.</p>}
      {cart?.items.length > 0 && (
        <>
          <p>From {cart.restaurant.name}.</p>
          <OrderLines items={cart.items} total={cart.total} />
        </>
      )}
      {cart?.avoid_allergens.map((name) => (
        <p key={name}>No {name.replaceAll('_', ' ')} (said in chat)</p>
      ))}
      <Link to="/cart">Open the cart</Link>
    </section>
  )
}
