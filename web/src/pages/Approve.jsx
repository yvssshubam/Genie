import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import Link from '../Link.jsx'
import { goTo } from '../navigation.js'
import OrderLines from '../OrderLines.jsx'
import Problem from '../Problem.jsx'

// Opening this page approves nothing. Only the button sends the yes.
export default function Approve({ previewId, loadUser }) {
  const path = `/api/previews/${encodeURIComponent(previewId)}`
  const [preview, setPreview] = useState(null)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    callServer('GET', path).then(setPreview).catch(setProblem)
  }, [path])

  async function run(action) {
    setBusy(true)
    setProblem(null)
    try {
      await action()
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  const approve = () =>
    run(async () => {
      const order = await callServer('POST', `${path}/approve`)
      setPreview({ ...preview, order_id: order.order_id }) // now it shows "Order placed"
    })

  const giveAddress = (address) =>
    run(async () => {
      const next = await callServer('POST', `${path}/address`, { address_text: address })
      await loadUser() // a home address is saved in the profile too
      goTo(`/approve/${next.confirmation_id}`)
    })

  if (!preview) return problem ? <Problem problem={problem} /> : <p>Loading...</p>
  if (preview.order_id) return <Placed preview={preview} />
  return (
    <>
      <h1>Check your order</h1>
      <p>From {preview.restaurant_name}.</p>
      <OrderLines items={preview.items} total={preview.total} />
      <p>About {preview.eta_minutes} minutes.</p>
      {preview.notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
      {preview.address_text && <p>Deliver to: {preview.address_text}, {preview.city}</p>}
      <Problem problem={problem} />
      <NextStep preview={preview} busy={busy} onApprove={approve} onAddress={giveAddress} />
      <p>
        <Link to="/cart">Back to my cart</Link>
      </p>
    </>
  )
}

// Also shown after a refresh: the server remembers which order this preview became.
function Placed({ preview }) {
  return (
    <>
      <h1 role="status">Order placed</h1>
      <p>From {preview.restaurant_name}.</p>
      <OrderLines items={preview.items} total={preview.total} />
      <p>
        <Link to={`/orders/${preview.order_id}`}>Track your order</Link>
      </p>
      <p>You can go back to Claude or Cursor now and say: I approved it.</p>
    </>
  )
}

function NextStep({ preview, busy, onApprove, onAddress }) {
  if (preview.replaced_by) {
    return (
      <p>
        You already gave the address. <Link to={`/approve/${preview.replaced_by}`}>Go on</Link>
      </p>
    )
  }
  if (preview.problem) {
    return <p className="problem">{preview.problem.message} Please preview your cart again.</p>
  }
  if (preview.question) {
    return <AskAddress question={preview.question} city={preview.city} busy={busy} onAddress={onAddress} />
  }
  return (
    <>
      {preview.approval.reasons.map((reason) => (
        <p key={reason.code} className="problem">
          {reason.message}
        </p>
      ))}
      <button type="button" disabled={busy} onClick={onApprove}>
        Approve and place order: ₹{preview.total}
      </button>
    </>
  )
}

// The first yes. It places no order: it leads to a new preview with this address.
function AskAddress({ question, city, busy, onAddress }) {
  const [address, setAddress] = useState('')

  function send(event) {
    event.preventDefault()
    onAddress(address)
  }

  return (
    <form onSubmit={send}>
      <p>{question}</p>
      <label>
        Delivery address in {city}
        <input
          required
          maxLength={300}
          value={address}
          onChange={(event) => setAddress(event.target.value)}
        />
      </label>
      <button disabled={busy}>Yes, use this address</button>
    </form>
  )
}
