import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import { firstDish, minutesLeft, orderForTheTable } from '../orderStatus.js'
import OrderStatus from '../pieces/OrderStatus.jsx'

const EVERY = 10_000

// The set table after ordering. The order is loaded once. After that, its status comes from the same
// stream as the lines in the chat: `order` already has the newest one. Cancel calls our server
// directly: no AI is involved. onChange() reads the status of all orders again.
export default function StatusPage({ orderId, order, setOrder, otherOrder, now, onProblem, onChange, onAgain }) {
  const path = `/api/orders/${encodeURIComponent(orderId)}`
  const [busy, setBusy] = useState(false)
  const isHere = Boolean(order)

  useEffect(() => {
    if (isHere) return
    const load = () => callServer('GET', path).then(setOrder).catch(onProblem)
    load()
    const timer = setInterval(load, EVERY) // only until it is here
    return () => clearInterval(timer)
  }, [path, isHere, setOrder, onProblem])

  async function cancel() {
    if (busy) return
    setBusy(true)
    try {
      setOrder({ ...order, ...(await callServer('POST', `${path}/cancel`)) })
    } catch (error) {
      onProblem(error) // for example: the cooking has started
    }
    await onChange().catch(() => {})
    setBusy(false)
  }

  if (!order) return <main className="status" />
  return (
    <OrderStatus
      order={orderForTheTable(order, now)}
      otherOrder={otherOrder && { dishName: firstDish(otherOrder), minutes: minutesLeft(otherOrder, now) }}
      onCancel={cancel}
      onMenu={() => goTo('/')}
      onAgain={() => onAgain(order)}
      onOtherOrder={() => goTo(`/orders/${otherOrder.order_id}`)}
    />
  )
}
