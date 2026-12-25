import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { useForm } from '../cover/useForm.js'
import { goTo } from '../navigation.js'
import { Field } from '../pieces/FoodRules.jsx'
import Icon, { Leaf } from '../pieces/Icon.jsx'
import { OfflinePage } from '../pieces/SmallPages.jsx'
import { Problem } from './PlainPage.jsx'

// For orders from Claude or Cursor. Opening this page approves nothing: only the button is a yes.
export default function Approve({ previewId, loadUser, loadCart, loadOrders }) {
  const path = `/api/previews/${encodeURIComponent(previewId)}`
  const [preview, setPreview] = useState(null)
  const [loadProblem, setLoadProblem] = useState(null)
  const form = useForm(approve)

  useEffect(() => {
    callServer('GET', path).then(setPreview).catch(setLoadProblem)
  }, [path])

  async function approve() {
    const order = await callServer('POST', `${path}/approve`)
    setPreview({ ...preview, order_id: order.order_id }) // now it shows "Order placed"
    loadCart().catch(() => {}) // it is empty now
    loadOrders().catch(() => {})
  }

  const giveAddress = (address) =>
    form.run(async () => {
      const next = await callServer('POST', `${path}/address`, { address_text: address })
      await loadUser() // a home address is saved in the profile too
      goTo(`/approve/${next.confirmation_id}`)
    })

  if (loadProblem) return <OfflinePage problem={loadProblem} />
  if (!preview) return <div className="plain" />
  const isPlaced = Boolean(preview.order_id)
  return (
    <div className="plain">
      <main className="plain-page">
        <div className="plain-inner is-narrow plain-form">
          <button className="brand" onClick={() => goTo('/')}>
            <Leaf /> <span>Twiggy</span>
          </button>
          <h1 className="plain-title" role="status">
            {isPlaced ? 'Order placed' : 'Check your order'}
          </h1>
          <Order preview={preview} />
          <Problem problem={form.problem} />
          {isPlaced ? (
            <Placed orderId={preview.order_id} />
          ) : (
            <NextStep preview={preview} busy={form.busy} onApprove={form.onSubmit} onAddress={giveAddress} />
          )}
        </div>
      </main>
    </div>
  )
}

function Order({ preview }) {
  return (
    <>
      <p className="small">
        From {preview.restaurant_name}, about {preview.eta_minutes} minutes
      </p>
      {preview.items.map((item) => (
        <p key={item.dish_id} className="bill-line">
          <span>
            {item.quantity} × {item.name}
            {item.spice_level !== null && `, Spice ${item.spice_level}`}
          </span>
          <span>₹{item.line_total}</span>
        </p>
      ))}
      {/* The same label that Claude or Cursor says, and the address, which they never get. */}
      {preview.address_text && (
        <p className="fact">
          <Icon name="pin" size={21} />{' '}
          <span>
            <b>{preview.deliver_to}</b>
            <br />
            {preview.address_text}
          </span>
        </p>
      )}
      {preview.notes.map((note) => (
        <p key={note} className="fact">
          <Icon name="shield" size={21} /> <span>{note}</span>
        </p>
      ))}
      <p className="total">
        Total <b>₹{preview.total}</b>
      </p>
    </>
  )
}

// Also shown after a refresh: the server remembers which order this preview became.
function Placed({ orderId }) {
  return (
    <>
      <button className="main-button" onClick={() => goTo(`/orders/${orderId}`)}>
        Track your order
      </button>
      <p className="small">You can go back to Claude or Cursor now and say: I approved it.</p>
    </>
  )
}

function NextStep({ preview, busy, onApprove, onAddress }) {
  const [address, setAddress] = useState('')
  if (preview.replaced_by) {
    return (
      <>
        <p>You already gave the address.</p>
        <button className="main-button" onClick={() => goTo(`/approve/${preview.replaced_by}`)}>
          Go on
        </button>
      </>
    )
  }
  if (preview.problem) {
    return (
      <>
        <p className="warning">{preview.problem.message} Please check your cart again.</p>
        <button className="main-button" onClick={() => goTo('/cart')}>
          Check your cart
        </button>
      </>
    )
  }
  if (preview.question) {
    return (
      <form
        className="plain-form"
        onSubmit={(event) => {
          event.preventDefault()
          onAddress(address)
        }}
      >
        <p>{preview.question}</p>
        <Field
          label={`Address in ${preview.city}`}
          autoComplete="street-address"
          required
          maxLength={300}
          value={address}
          onChange={setAddress}
        />
        <button className="main-button" disabled={busy}>
          Use this address
        </button>
      </form>
    )
  }
  const { reasons } = preview.approval
  return (
    <form className="plain-form" onSubmit={onApprove}>
      {reasons.map((reason) => (
        <p key={reason.code} className="warning">
          {reason.message}
        </p>
      ))}
      <button className="main-button" disabled={busy}>
        {reasons.length > 0 ? `Place it for exactly ₹${preview.total}` : `Approve and place order: ₹${preview.total}`}
      </button>
      <button type="button" className="second-button" onClick={() => goTo('/cart')}>
        Back to your order
      </button>
    </form>
  )
}
