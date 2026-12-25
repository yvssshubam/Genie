import { useState } from 'react'

// Sends a form once at a time, and keeps what the server says when it refuses.
export function useForm(send) {
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  async function run(action) {
    setBusy(true)
    setProblem(null)
    try {
      await action()
    } catch (error) {
      setProblem(error)
    }
    setBusy(false)
  }

  function onSubmit(event) {
    event.preventDefault()
    if (!busy) run(send)
  }

  return { problem, setProblem, busy, run, onSubmit }
}
