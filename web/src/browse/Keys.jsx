import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { useForm } from '../cover/useForm.js'
import { OfflinePage } from '../pieces/SmallPages.jsx'
import { Problem } from './PlainPage.jsx'

export default function Keys() {
  const [list, setList] = useState(null) // { mcp_url, keys }
  const [newKey, setNewKey] = useState(null) // the server sends it only once
  const [loadProblem, setLoadProblem] = useState(null)
  const form = useForm(() => change('/api/keys'))

  useEffect(() => {
    callServer('GET', '/api/keys').then(setList).catch(setLoadProblem)
  }, [])

  // Making and cancelling both answer with the whole new list.
  async function change(path) {
    const answer = await callServer('POST', path)
    setList(answer)
    setNewKey(answer.key ?? null)
  }

  if (loadProblem) return <OfflinePage problem={loadProblem} />
  if (!list) return null
  return (
    <form className="plain-form" onSubmit={form.onSubmit}>
      <h1 className="plain-title">Order from Claude or Cursor</h1>
      <p>
        A personal key lets your AI app search, fill your cart and prepare an order for you. It
        always follows your food rules. You approve every order here, on Twiggy.
      </p>
      <Problem problem={form.problem} />
      <div role="status">{newKey && <NewKey secret={newKey} url={list.mcp_url} />}</div>
      <button className="main-button" disabled={form.busy}>
        Make a new key
      </button>
      <section className="plain-form plain-section">
        <h2>Your keys</h2>
        {list.keys.length === 0 && <p className="small">You have no keys.</p>}
        {list.keys.map((key) => (
          <p key={key.id} className="blocked-line">
            <span>
              Key ending in <b>{key.last_letters}</b>, made on {day(key.created_at)}, works until{' '}
              {day(key.expires_at)}
            </span>
            <button
              type="button"
              className="add-quiet"
              disabled={form.busy}
              aria-label={`Cancel the key ending in ${key.last_letters}`}
              onClick={() => form.run(() => change(`/api/keys/${key.id}/cancel`))}
            >
              Cancel
            </button>
          </p>
        ))}
      </section>
    </form>
  )
}

function day(time) {
  return new Date(time).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

function NewKey({ secret, url }) {
  const server = { url, headers: { Authorization: `Bearer ${secret}` } }
  const cursor = JSON.stringify({ mcpServers: { twiggy: server } }, null, 2)
  const claude = `claude mcp add --transport http twiggy ${url} --header "Authorization: Bearer ${secret}"`
  return (
    <section className="plain-form">
      <h2>Your new key</h2>
      <p>
        <b>Copy it now. We can’t show it again.</b> Keep it private, like a password.
      </p>
      <CopyBox label="Key" text={secret} />
      <CopyBox label="For Claude Code: run this in a terminal" text={claude} />
      <CopyBox label="For Cursor: put this in .cursor/mcp.json" text={cursor} />
    </section>
  )
}

function CopyBox({ label, text }) {
  const [said, setSaid] = useState('Copy')

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setSaid('Copied')
    } catch {
      setSaid('Please select and copy it')
    }
  }

  return (
    <div>
      <b>{label}</b>
      <pre className="copy">{text}</pre>
      <button type="button" className="add-quiet" onClick={copy}>
        {said}
      </button>
    </div>
  )
}
