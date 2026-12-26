import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import { firstDish, isLive, statusInWords } from '../orderStatus.js'
import { PastOrder } from '../pieces/SmallPieces.jsx'
import { Problem, YouTabs } from './PlainPage.jsx'

// `live` changes with each new status, so an order that is on its way stays up to date.
export default function OrdersPage({ live }) {
  const [orders, setOrders] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', '/api/orders')
      .then((answer) => setOrders(answer.orders))
      .catch(setProblem)
  }, [live])

  return (
    <>
      <h1 className="plain-title">Your orders</h1>
      <YouTabs current="Orders" />
      {!orders && <Problem problem={problem} />}
      {orders?.length === 0 && (
        <div className="plain-form">
          <p>No orders yet.</p>
          <button className="main-button" onClick={() => goTo('/')}>
            Open the menu
          </button>
        </div>
      )}
      {orders?.map((order) => (
        <PastOrder
          key={order.order_id}
          order={{
            label: order.items.map((item) => `${item.quantity} × ${item.name}`).join(', '),
            restaurant: order.restaurant_name,
            total: order.total,
            firstDish: firstDish(order),
            status: statusInWords(order),
            isLive: isLive(order),
          }}
          onTrack={() => goTo(`/orders/${order.order_id}`)}
        />
      ))}
    </>
  )
}
