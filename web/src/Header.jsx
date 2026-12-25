import Link from './Link.jsx'

// The small bar of a page without tabs, such as "Set up your profile".
export default function Header({ onLogOut }) {
  return (
    <header className="plain-bar">
      <Logo />
      {onLogOut && (
        <button type="button" className="plain" onClick={onLogOut}>
          Log out
        </button>
      )}
    </header>
  )
}

export function Logo({ onPhoto = false }) {
  return (
    <Link className="logo" to="/">
      <img src={onPhoto ? '/twiggy-leaf-mango.svg' : '/twiggy-leaf.svg'} alt="" />
      Twiggy
    </Link>
  )
}
