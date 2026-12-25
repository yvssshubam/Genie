import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import Problem from '../Problem.jsx'

export default function Keys() {
  const [list, setList] = useState(null) // { mcp_url, keys }
  const [newKey, setNewKey] = useState(null) // the server sends it only once
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    callServer('GET', '/api/keys').then(setList).catch(setProblem)
  }, [])

  // Making and cancelling both answer with the whole new list.
  async function change(path) {
    setBusy(true)
    setProblem(null)
    try {
      const answer = await callServer('POST', path)
      setList(answer)
      setNewKey(answer.key ?? null)
    } catch (error) {
      setProblem(error)
    } finally {
      setBusy(false)
    }
  }

  if (!list) return problem ? <LoadProblem problem={problem} /> : <Loading />
  return (
    <div className="stack narrow">
      <h1 className="page-title">Order from Claude or Cursor</h1>
      <p>
        A personal key lets your AI app search, fill your cart and prepare an order for you. It
        always follows your food rules. You approve every order here, on Twiggy.
      </p>
      <Problem problem={problem} />
      <div role="status">{newKey && <NewKey secret={newKey} url={list.mcp_url} />}</div>
      <button type="button" className="btn" disabled={busy} onClick={() => change('/api/keys')}>
        Make a new key
      </button>
      <h2 className="section-title">Your keys</h2>
      {list.keys.length === 0 ? (
        <p className="small">You have no keys.</p>
      ) : (
        <ul className="rows">
          {list.keys.map((key) => (
            <li key={key.id}>
              <span>
                Key ending in <strong>{key.last_letters}</strong>, made on {day(key.created_at)}, works
                until {day(key.expires_at)}
              </span>
              <button
                type="button"
                className="btn-add"
                disabled={busy}
                aria-label={`Cancel the key ending in ${key.last_letters}`}
                onClick={() => change(`/api/keys/${key.id}/cancel`)}
              >
                Cancel
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function day(time) {
  return new Date(time).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

function NewKey({ secret, url }) {
  const cursor = JSON.stringify(
    { mcpServers: { twiggy: { url, headers: { Authorization: `Bearer ${secret}` } } } },
    null,
    2,
  )
  const claude = `claude mcp add --transport http twiggy ${url} --header "Authorization: Bearer ${secret}"`
  return (
    <section className="stack">
      <h2 className="section-title">Your new key</h2>
      <p>
        <strong>Copy it now. We can&apos;t show it again.</strong> Keep it private, like a password.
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
    <div className="stack-small">
      <b>{label}</b>
      <pre className="copy">{text}</pre>
      <button type="button" className="btn-second" onClick={copy}>
        {said}
      </button>
    </div>
  )
}
