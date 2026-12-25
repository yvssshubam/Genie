import { useState } from 'react'
import { callServer } from '../api.js'
import AuthPage from '../AuthPage.jsx'
import Link from '../Link.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'

export default function SignUp({ loadUser }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  async function signUp(event) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      await callServer('POST', '/api/signup', { email, password })
      await loadUser()
      goTo('/setup')
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  return (
    <AuthPage title="Sign up" onSubmit={signUp}>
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
        Password (at least 8 characters)
        <input
          type="password"
          required
          minLength={8}
          maxLength={128}
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      <Problem problem={problem} />
      <button className="btn" disabled={busy}>Sign up</button>
      <p className="small">
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </AuthPage>
  )
}
