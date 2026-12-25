import { cartLabel } from './cartWords.js'
import Icon from './Icon.jsx'
import Link from './Link.jsx'

// The cart at the right end of the laptop bar. `count` is the number of dishes in the cart.
export default function CartButton({ count }) {
  return (
    <Link
      className={count > 0 ? 'cart-button has-items' : 'cart-button'}
      to="/cart"
      aria-label={cartLabel(count)}
    >
      <CartIcon count={count} />
      Cart
    </Link>
  )
}

// The bag with the small yellow number. Also used in the bars on a phone.
export function CartIcon({ count, size = 22 }) {
  return (
    <span className="cart-icon">
      <Icon name="cart" size={size} />
      {count > 0 && <span className="cart-number">{count}</span>}
    </span>
  )
}
