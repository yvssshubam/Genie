import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { dishPicture, hidePicture } from '../dishPicture.js'
import Empty from '../Empty.jsx'
import Link from '../Link.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import { isOver, STATUS_IN_WORDS } from '../orderStatus.js'
import PictureNote from '../PictureNote.jsx'

export default function Orders() {
  const [orders, setOrders] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', '/api/orders')
      .then((answer) => setOrders(answer.orders))
      .catch(setProblem)
  }, [])

  if (problem) return <LoadProblem problem={problem} />
  if (!orders) return <Loading />
  return (
    <div className="stack narrow">
      <h1 className="page-title">Your orders</h1>
      {orders.length === 0 ? (
        <Empty icon="orders" title="No orders yet">
          <Link className="btn" to="/">
            Ask Genie
          </Link>
        </Empty>
      ) : (
        <>
          <div>
            {orders.map((order) => (
              <OrderRow key={order.order_id} order={order} />
            ))}
          </div>
          <PictureNote />
        </>
      )}
    </div>
  )
}

function OrderRow({ order }) {
  const day = new Date(order.placed_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
  return (
    <article className="order-row">
      <img src={dishPicture(order.items[0].name)} alt="" onError={hidePicture} />
      <div className="dish-body">
        <h2 className="dish-name">
          {order.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')}
        </h2>
        <p className="small">
          {order.restaurant_name}, {day}
        </p>
        <p className="facts">
          <b>₹{order.total}</b>
          <span className={isOver(order.status) ? 'status' : 'status status-now'}>
            {STATUS_IN_WORDS[order.status]}
          </span>
        </p>
      </div>
      <Link className="btn-add" to={`/orders/${order.order_id}`}>
        {isOver(order.status) ? 'View' : 'Track'}
      </Link>
    </article>
  )
}
