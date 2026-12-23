import { useState } from 'react'
import { callServer } from '../api.js'
import Link from '../Link.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'

export default function LogIn({ loadUser }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  async function logIn(event) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      await callServer('POST', '/api/login', { email, password })
      const user = await loadUser()
      if (!user.profile) goTo('/setup')
      // Any other page asked for the login itself, such as an approval link. Stay on it.
      else if (window.location.pathname === '/login') goTo('/')
    } catch (error) {
      setProblem(error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={logIn}>
      <h1>Log in</h1>
      <label>
        Email
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      </label>
      <label>
        Password
        <input
          type="password"
          required
          maxLength={128}
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      <Problem problem={problem} />
      <button disabled={busy}>Log in</button>
      <p>
        New here? <Link to="/signup">Sign up</Link>
      </p>
    </form>
  )
}
