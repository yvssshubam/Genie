import Link from '../Link.jsx'

export default function Home({ user }) {
  return (
    <>
      <h1>Twiggy</h1>
      <p>Tell Genie what you feel like eating. Coming soon.</p>
      {!user && (
        <p>
          <Link to="/signup">Sign up</Link> or <Link to="/login">log in</Link> to start.
        </p>
      )}
      {user && !user.profile.food_rules_done && (
        <p>
          Next: <Link to="/food-rules">choose your diet and allergies</Link>.
        </p>
      )}
      {user?.profile.food_rules_done && (
        <p>
          Your food rules are saved. <Link to="/food-rules">Change them</Link>.
        </p>
      )}
    </>
  )
}
