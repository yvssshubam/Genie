// Reads the cart from the server, and the checked copy of it (the preview) for the checkout page.
// useCheckout.js says what is in an order.
import { callServer } from '../api.js'
import { pageFromChat } from '../chat/pageFromChat.js'
import { splitName } from '../pieces/splitName.js'

// The preview of the chat is used while it is still true, or else the one on the screen (`shown`,
// if there is one). The server decides if it is true: any change of the cart ends it. Then a new one
// is made.
export async function readOrder({ chat, shown, loadCart }) {
  const cart = await loadCart()
  if (cart.items.length === 0) return { cart, isEmpty: true }
  const more = shown?.more && shown.cart.version === cart.version ? shown.more : await otherDishes(cart)
  const message = messageOf(pageFromChat(chat)) ?? shown?.message ?? null
  const id = message?.id ?? shown?.preview?.confirmation_id
  if (id) {
    const preview = await callServer('GET', `/api/previews/${id}`)
    const isOpen = !preview.problem && !preview.order_id && !preview.replaced_by
    if (isOpen) return { cart, more, preview, message, problem: null }
  }
  return { cart, more, ...(await makePreview()) }
}

// The order for the page. When the cart is newer than the order, the page shows that cart at once,
// and the old preview can't be ordered (`isChecking`) while a new one is made.
export function orderNow(order, cart) {
  if (!order || !cart || order.cart.version >= cart.version) return order
  if (cart.items.length === 0) return { cart, isEmpty: true }
  const isSamePlace = order.cart.restaurant?.restaurant_id === cart.restaurant.restaurant_id
  const old = isSamePlace ? order : { more: [], preview: null, message: null, problem: null }
  return { ...old, cart, isEmpty: false, isChecking: true }
}

// We don't know if this order is still true. It stays on the page and can't be placed, until the page
// has read it again.
export const inDoubt = (order) => (order && !order.isEmpty ? { ...order, isChecking: true } : order)

export const messageOf = ({ preview, line }) => preview && { ...preview, why: line }

export async function makePreview() {
  try {
    return { preview: await callServer('POST', '/api/previews'), message: null, problem: null }
  } catch (problem) {
    return { preview: null, message: null, problem }
  }
}

// The best rated dishes of the same restaurant, each name once, and none that is in the cart.
export async function otherDishes({ restaurant, items }) {
  const menu = await callServer('GET', `/api/restaurants/${restaurant.restaurant_id}/menu`)
  const names = new Set(items.map((item) => splitName(item.name).name))
  const others = []
  for (const dish of menu.dishes) {
    const { name } = splitName(dish.name)
    if (names.has(name) || others.length === 6) continue
    names.add(name)
    others.push({ ...dish, restaurant })
  }
  return others
}
