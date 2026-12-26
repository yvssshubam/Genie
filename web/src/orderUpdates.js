// What the page knows about the orders on their way, and the lines about them in the chat.
// It only adds: the same status never gives a second line, and a slow answer never goes back.
import { isLive } from './orderStatus.js'

// A status can only move to the right.
const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED']
const MOST_SHOWN = 2 // lines in the talk box. "Our chat so far" has all of them

export const NO_UPDATES = { orders: [], lines: [] }

const isFurther = (order, before) => STEPS.indexOf(order.status) > STEPS.indexOf(before.status)

// `orders` comes from the stream or from GET /api/orders/updates. Gives `known` itself when nothing
// is new. A line is { id, orderId, text, since, isNews, isChange }:
//   isNews    the talk box shows it. Not for an order that had already ended when the page opened
//   isChange  it happened while the page was open, and not only before it
export function addUpdates(known, orders) {
  const all = new Map(known.orders.map((order) => [order.order_id, order]))
  const lines = []
  for (const order of orders) {
    const before = all.get(order.order_id)
    if (before && !isFurther(order, before)) continue
    all.set(order.order_id, order)
    if (!order.line) continue
    lines.push({
      id: `${order.order_id} ${order.status}`,
      orderId: order.order_id,
      text: order.line,
      since: order.since,
      isNews: Boolean(before) || isLive(order),
      isChange: Boolean(before),
    })
  }
  const isNew = orders.some((order) => all.get(order.order_id) === order)
  if (!isNew) return known
  lines.sort((one, other) => new Date(one.since) - new Date(other.since))
  return {
    orders: [...all.values()].sort((one, other) => new Date(other.placed_at) - new Date(one.placed_at)),
    lines: [...known.lines, ...lines],
  }
}

// For a new chat. The orders stay known, so only what happens from now on gives a line.
export const withoutLines = (known) => ({ ...known, lines: [] })

// The lines for the talk box: the newest one of each order, unless it was closed.
export function newsOf(lines, closedIds) {
  const newest = new Map(lines.map((line) => [line.orderId, line])) // a later one replaces the earlier
  return lines
    .filter((line) => newest.get(line.orderId) === line && line.isNews && !closedIds.includes(line.id))
    .slice(-MOST_SHOWN)
}

// The order of the order page, which has the address too, with the newest status that we know.
// null while no order is open.
export function newerOf(order, orders) {
  const update = order && orders.find((one) => one.order_id === order.order_id)
  return update && isFurther(update, order) ? { ...order, ...update } : order
}
