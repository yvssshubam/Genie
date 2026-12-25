import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import { firstDish, isLive, minutesLeft, orderForTheTable } from '../orderStatus.js'
import OrderStatus from '../pieces/OrderStatus.jsx'

const EVERY = 10_000

// The set table after ordering. Cancel calls our server directly: no AI is involved.
export default function StatusPage({ orderId, order, setOrder, otherOrder, now, onProblem, onChange, onAgain }) {
  const path = `/api/orders/${encodeURIComponent(orderId)}`
  const [busy, setBusy] = useState(false)
  const isWaiting = !order || isLive(order)

  useEffect(() => {
    if (!isWaiting) return
    const load = () => callServer('GET', path).then(setOrder).catch(onProblem)
    load()
    const timer = setInterval(load, EVERY)
    return () => clearInterval(timer)
  }, [path, isWaiting, setOrder, onProblem])

  async function cancel() {
    if (busy) return
    setBusy(true)
    try {
      await callServer('POST', `${path}/cancel`)
    } catch (error) {
      onProblem(error) // for example: the cooking has started
    }
    await callServer('GET', path).then(setOrder).catch(onProblem)
    onChange().catch(() => {})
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
