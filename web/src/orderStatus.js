// An order as the pages show it. The server decides the status and if it can still be cancelled.
import { splitName } from './pieces/splitName.js'
import { clock } from './times.js'

const STATUSES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
const TITLES = ['Order placed', 'Accepted', 'Cooking now', 'On its way', 'Delivered']
const SHORT = ['Placed', 'Accepted', 'Cooking', 'On its way', 'Delivered']

export const isLive = (order) => !['DELIVERED', 'CANCELLED'].includes(order.status)

export const statusInWords = (order) =>
  order.status === 'CANCELLED' ? 'Cancelled' : SHORT[STATUSES.indexOf(order.status)]

const arrival = (order) => new Date(order.placed_at).getTime() + order.eta_minutes * 60_000

// At least 1: the server says when it has arrived.
export function minutesLeft(order, now) {
  const left = Math.ceil((arrival(order) - now) / 60_000)
  return Math.min(order.eta_minutes, Math.max(1, left))
}

export const firstDish = (order) => splitName(order.items[0].name).name

// What <OrderStatus> needs. `order` is the answer of GET /api/orders/{id}.
export function orderForTheTable(order, now) {
  const isCancelled = order.status === 'CANCELLED'
  const step = isCancelled ? 1 : STATUSES.indexOf(order.status)
  const isLate = isLive(order) && now > arrival(order) + 60_000
  const from = order.restaurant_name
  const notes = [
    `We’ve sent it to ${from}.`,
    `${from} has your order.`,
    `${from} is making your food.`,
    `Your food has left ${from}.`,
    `From ${from}.`,
  ]
  let note = notes[step]
  if (isLate) note = 'It’s taking a little longer than planned.'
  if (isCancelled) note = 'Nothing will arrive.'
  return {
    title: isCancelled ? 'Cancelled' : TITLES[step],
    note,
    step,
    isCancelled,
    isLate,
    minutesLeft: minutesLeft(order, now),
    minutesAtStart: order.eta_minutes,
    arrivesAt: clock(arrival(order)),
    lines: order.items.map((item) => ({
      label: `${item.quantity} × ${item.name}`,
      price: item.line_total,
    })),
    total: order.total,
    address: `${order.address_text}, ${order.city}`,
    dishName: firstDish(order),
    canCancel: order.can_cancel,
  }
}
