import CartButton from './CartButton.jsx'
import { Logo } from './Header.jsx'
import Icon from './Icon.jsx'
import Link from './Link.jsx'
import { usePath } from './navigation.js'

// The bar on a laptop. On a phone the stylesheet hides it: see BottomTabs.jsx.
export default function TopBar({ user, cartCount }) {
  const path = usePath()
  const here = (isHere) => (isHere ? 'page' : undefined)
  return (
    <header className="top-bar">
      <Logo />
      <Place profile={user.profile} />
      <nav aria-label="Main">
        <Link className="top-link" to="/" aria-current={here(path === '/' || path === '/chat')}>
          Genie
        </Link>
        <Link
          className="top-link"
          to="/restaurants"
          aria-current={here(path.startsWith('/restaurants'))}
        >
          Restaurants
        </Link>
        <Link className="top-link" to="/orders" aria-current={here(path.startsWith('/orders'))}>
          Orders
        </Link>
      </nav>
      <div className="top-end">
        <Link className="me" to="/food-rules" aria-label="My food rules">
          <Icon name="you" size={22} />
        </Link>
        <CartButton count={cartCount} />
      </div>
    </header>
  )
}

// Where the food goes. A tap opens the page where the place can be changed.
export function Place({ profile }) {
  const { address_text: address, city, delivery_label: label } = profile
  return (
    <Link className="place" to="/food-rules">
      <Icon name="pin" size={19} />
      <span className="sr-only">Delivering to: </span>
      <span className="place-name">{address ? `${address}, ${city}` : label}</span>
      <Icon name="down" size={15} />
    </Link>
  )
}
