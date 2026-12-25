import { CartIcon } from './CartButton.jsx'
import { cartLabel } from './cartWords.js'
import Icon from './Icon.jsx'
import Link from './Link.jsx'
import { usePath } from './navigation.js'

// The bar at the bottom of a phone. On a laptop the stylesheet hides it: see TopBar.jsx.
export default function BottomTabs({ cartCount }) {
  const path = usePath()
  const here = (to) => (path.startsWith(to) ? 'page' : undefined)
  return (
    <nav className="bottom-tabs" aria-label="Main">
      <Link className="tab" to="/" aria-current={path === '/' || path === '/chat' ? 'page' : undefined}>
        <Icon name="genie" size={24} />
        Genie
      </Link>
      <Link className="tab" to="/restaurants" aria-current={here('/restaurants')}>
        <Icon name="food" size={24} />
        Food
      </Link>
      <Link
        className="tab"
        to="/cart"
        aria-current={here('/cart')}
        aria-label={cartLabel(cartCount)}
      >
        <CartIcon count={cartCount} size={24} />
        Cart
      </Link>
      <Link className="tab" to="/orders" aria-current={here('/orders')}>
        <Icon name="orders" size={24} />
        Orders
      </Link>
      <Link className="tab" to="/food-rules" aria-current={here('/food-rules')}>
        <Icon name="you" size={24} />
        You
      </Link>
    </nav>
  )
}
