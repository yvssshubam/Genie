import { useEffect, useState } from 'react'

export default function App() {
  const [server, setServer] = useState('checking...')

  useEffect(() => {
    fetch('/healthz')
      .then((response) => setServer(response.ok ? 'running' : 'not running'))
      .catch(() => setServer('not running'))
  }, [])

  return (
    <main>
      <h1>Twiggy</h1>
      <p>Tell Genie what you feel like eating. Coming soon.</p>
      <p>Server: {server}</p>
    </main>
  )
}
