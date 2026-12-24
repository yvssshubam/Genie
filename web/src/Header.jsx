import Link from './Link.jsx'

export default function Header({ user, onLogOut }) {
  return (
    <header>
      <Link to="/">Twiggy</Link>
      {user ? (
        <>
          <span>
            Delivering to:{' '}
            {user.profile ? (
              <Link to="/food-rules">{user.profile.delivery_label}</Link>
            ) : (
              <Link to="/setup">not chosen yet</Link>
            )}
          </span>
          <Link to="/chat">Genie</Link>
          <Link to="/cart">Cart</Link>
          <button type="button" onClick={onLogOut}>
            Log out
          </button>
        </>
      ) : (
        <>
          <span>Delivering to: not chosen yet</span>
          <Link to="/login">Log in</Link>
        </>
      )}
    </header>
  )
}
