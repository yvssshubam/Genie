import Icon from './Icon.jsx'

// "Check your cart", in yellow. Show it only when something is in the cart.
// place: "on-talk" (phones: a tab on top of the talk box), "in-talk" (laptops: inside it), "on-browse" (bottom of Browse)
export default function CartButton({ place, count, total, onClick }) {
  const dishes = count === 1 ? '1 dish' : `${count} dishes`
  return (
    <button className={`cart-button ${place}`} onClick={onClick} aria-label={`Check your cart, ${dishes}, ₹${total}`}>
      <span className="cart-icon">
        <Icon name="bag" size={23} />
        <span className="cart-number">{count}</span>
      </span>
      <span className="cart-label">Check your cart</span>
      <b>₹{total}</b>
      <Icon name="right" size={18} />
    </button>
  )
}
