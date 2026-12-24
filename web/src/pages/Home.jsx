import Link from '../Link.jsx'

export default function Home({ user }) {
  return (
    <>
      <h1>Twiggy</h1>
      <p>Tell Genie what you feel like eating.</p>
      {!user && (
        <p>
          <Link to="/signup">Sign up</Link> or <Link to="/login">log in</Link> to start.
        </p>
      )}
      {user && !user.profile && (
        <p>
          Next: <Link to="/setup">set up your profile</Link>.
        </p>
      )}
      {user?.profile && (
        <>
          <p>
            <Link to="/chat">Chat with Genie</Link>
          </p>
          <p>
            Your food rules are saved. <Link to="/food-rules">Change them</Link>.
          </p>
          <p>
            Or look around yourself: <Link to="/restaurants">restaurants near you</Link>.
          </p>
          <p>
            Do you use Claude or Cursor? <Link to="/keys">Order from there</Link>.
          </p>
        </>
      )}
    </>
  )
}
