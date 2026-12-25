import { useState } from 'react'
import { callServer } from '../api.js'
import { Logo } from '../Header.jsx'
import Link from '../Link.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'

// The first page for somebody who is not logged in.
export default function Home({ loadUser }) {
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  // Makes a new person, and then opens the normal setup page: see SetUpProfile.jsx.
  async function tryDemo() {
    setBusy(true)
    setProblem(null)
    try {
      await callServer('POST', '/api/demo')
      await loadUser()
      goTo('/setup')
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  return (
    <main className="welcome on-photo">
      <picture>
        <source media="(min-width: 820px) and (min-aspect-ratio: 4/3)" srcSet="/dishes/hero-wide.webp" />
        <img src="/dishes/hero-tall.webp" alt="" />
      </picture>
      <Logo onPhoto />
      <div className="welcome-words">
        <h1 className="hero-title">Can&apos;t decide what to eat?</h1>
        <p>Say what you feel like. Genie finds dishes you can eat.</p>
      </div>
      <div className="welcome-buttons">
        <Problem problem={problem} />
        <button type="button" className="btn btn-demo" disabled={busy} onClick={tryDemo}>
          Try the demo
        </button>
        <Link className="btn-second" to="/signup">
          Sign up
        </Link>
        <Link className="btn-second btn-dark" to="/login">
          Log in
        </Link>
      </div>
    </main>
  )
}
