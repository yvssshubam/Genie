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
      <h1 className="plain-title">Connect an app</h1>
      <p>
        With a personal key, any AI app that takes an MCP server with a key can search, fill your
        cart and prepare an order. It always follows your food rules.
      </p>
      <p>You approve every order on Twiggy.</p>
      <p className="small">
        ChatGPT and Gemini on the web need a sign-in that Twiggy doesn’t have yet.
      </p>
      <Problem problem={form.problem} />
      <div role="status">{newKey && <NewKey key={newKey} secret={newKey} url={list.mcp_url} />}</div>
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
  const value = `Bearer ${secret}`
  const server = { url, headers: { Authorization: value } }
  const cursor = JSON.stringify({ mcpServers: { twiggy: server } }, null, 2)
  const claude = `claude mcp add --transport http twiggy ${url} --header "Authorization: ${value}"`
  return (
    <section className="plain-form">
      <h2>Your new key</h2>
      <p>
        <b>Copy it now. We can’t show it again.</b> Keep it private, like a password.
      </p>
      <h2>For any app</h2>
      <CopyBox label="Address" text={url} />
      <CopyBox label="Header name" text="Authorization" />
      <CopyBox label="Header value" text={value} />
      <CopyBox label="Only the key, if your app adds “Bearer” itself" text={secret} />
      <h2>Claude</h2>
      <ol className="how-to">
        <li>In Claude, open Customize, then Connectors.</li>
        <li>Tap Add, then Add custom connector.</li>
        <li>Paste the address. If Claude asks about sign-in, choose No sign-in.</li>
        <li>Under Request headers, choose Authorization and paste the header value. If you don’t see it, open Advanced.</li>
        <li>Tap Add.</li>
      </ol>
      <h2>Claude Code</h2>
      <CopyBox label="Run this in a terminal" text={claude} />
      <h2>Cursor</h2>
      <ol className="how-to">
        <li>Open the file .cursor/mcp.json in your home folder, or make it.</li>
        <li>Paste the text below. If the file has other servers, add only the twiggy part.</li>
        <li>Save the file and restart Cursor.</li>
      </ol>
      <CopyBox label="For mcp.json" text={cursor} />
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
      <button type="button" className="add-quiet" aria-label={`${said}: ${label}`} onClick={copy}>
        {said}
      </button>
    </div>
  )
}
