import { useState } from 'react'
import { callServer } from '../api.js'
import NameField from '../NameField.jsx'
import Problem from '../Problem.jsx'

// For an account from before we asked for a name. App shows it instead of any other page, and
// afterwards the page the person wanted, such as an approval link.
export default function AskName({ loadUser }) {
  const [name, setName] = useState('')
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      await callServer('PUT', '/api/profile/name', { name })
      await loadUser()
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  return (
    <form className="stack" onSubmit={save}>
      <h1 className="page-title">What is your name?</h1>
      <NameField name={name} setName={setName} />
      <Problem problem={problem} />
      <button className="btn" disabled={busy}>Save</button>
    </form>
  )
}
