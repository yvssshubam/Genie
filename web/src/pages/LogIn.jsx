import { useState } from 'react'
import { callServer } from '../api.js'
import AuthPage from '../AuthPage.jsx'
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
    <AuthPage title="Log in" onSubmit={logIn}>
      <label className="field">
        Email
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      </label>
      <label className="field">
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
      <button className="btn" disabled={busy}>Log in</button>
      <p className="small">
        New here? <Link to="/signup">Sign up</Link>
      </p>
    </AuthPage>
  )
}
