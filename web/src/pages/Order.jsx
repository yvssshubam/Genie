import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import OrderLines from '../OrderLines.jsx'
import Problem from '../Problem.jsx'

const STATUS_IN_WORDS = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted by the restaurant',
  PREPARING: 'Being prepared',
  OUT_FOR_DELIVERY: 'On its way',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}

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

  if (!order) return problem ? <Problem problem={problem} /> : <p>Loading...</p>
  return (
    <>
      <h1>Your order</h1>
      <p role="status">
        <strong>{STATUS_IN_WORDS[order.status]}</strong>
      </p>
      <p>
        From {order.restaurant_name}, placed at {new Date(order.placed_at).toLocaleTimeString()}. About{' '}
        {order.eta_minutes} minutes in total.
      </p>
      <OrderLines items={order.items} total={order.total} />
      <p>
        Deliver to: {order.address_text}, {order.city}
      </p>
      <Problem problem={problem} />
      <button type="button" disabled={busy} onClick={() => update(false)}>
        Check the status again
      </button>{' '}
      {order.can_cancel && (
        <button type="button" disabled={busy} onClick={() => update(true)}>
          Cancel order
        </button>
      )}
    </>
  )
}
