import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { dishPicture, hidePicture } from '../dishPicture.js'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import OrderLines from '../OrderLines.jsx'
import { isOver, STATUS_IN_WORDS, stepsOfOrder } from '../orderStatus.js'
import PictureNote from '../PictureNote.jsx'
import Problem from '../Problem.jsx'

// The Cancel button calls our server directly. No AI is involved.
export default function Order({ orderId }) {
  const path = `/api/orders/${encodeURIComponent(orderId)}`
  const [order, setOrder] = useState(null)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    callServer('GET', path).then(setOrder).catch(setProblem)
  }, [path])

  async function update(cancelFirst) {
    setBusy(true)
    setProblem(null)
    try {
      if (cancelFirst) await callServer('POST', `${path}/cancel`)
    } catch (error) {
      setProblem(error)
    }
    try {
      setOrder(await callServer('GET', path)) // the new status, also after a refused cancel
    } catch (error) {
      setProblem(error)
    }
    setBusy(false)
  }

  if (!order) return problem ? <LoadProblem problem={problem} /> : <Loading />
  const isCancelled = order.status === 'CANCELLED'
  return (
    <div className="track">
      <img
        className={isCancelled ? 'track-picture is-faded' : 'track-picture'}
        src={dishPicture(order.items[0].name)}
        alt=""
        onError={hidePicture}
      />
      <div className="stack">
        <div>
          <p className="small">Your order</p>
          <h1 className="page-title" role="status">
            {STATUS_IN_WORDS[order.status]}
          </h1>
          <p className="small">
            From {order.restaurant_name}, placed at{' '}
            {new Date(order.placed_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}.
            {!isCancelled && ` About ${order.eta_minutes} minutes in total.`}
          </p>
        </div>
        <ol className="steps">
          {stepsOfOrder(order.status).map(({ words, step }) => (
            <li key={words} data-step={step} aria-current={step === 'now' ? 'step' : undefined}>
              {words}
            </li>
          ))}
        </ol>
        <div className="track-order">
          <OrderLines items={order.items} />
          <p className="fact">
            <Icon name="pin" size={19} />
            <span>
              Deliver to: {order.address_text}, {order.city}
            </span>
          </p>
          <p className="total">
            <span>Total</span>
            <b>₹{order.total}</b>
          </p>
        </div>
        <Problem problem={problem} />
        <div className="buttons">
          {isOver(order.status) ? (
            <Link className="btn" to="/">
              Ask Genie again
            </Link>
          ) : (
            <button type="button" className="btn" disabled={busy} onClick={() => update(false)}>
              Check the status again
            </button>
          )}
          {order.can_cancel && (
            <button type="button" className="btn-second" disabled={busy} onClick={() => update(true)}>
              Cancel order
            </button>
          )}
        </div>
        <PictureNote />
      </div>
    </div>
  )
}
