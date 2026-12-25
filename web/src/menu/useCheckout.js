import { useState } from 'react'
import { callServer } from '../api.js'
import { pageFromChat } from '../chat/pageFromChat.js'
import { splitName } from '../pieces/splitName.js'

// The order on the checkout page. The server checks the whole cart and saves an exact copy, the
// preview. Only a yes to that copy places the order.
//
// order: { cart, preview, message, more, problem }
//   message   { messageId, asksAgain, why } when the preview comes from the chat. Then the chat's own
//             confirm button is used, which asks a second time for an expensive order. `why` is in
//             the chat's words: only the chat knows a limit such as "under 300"
//   more      other dishes of the same restaurant
//   problem   why the cart can't be ordered. Then there is no preview
export function useCheckout({ loadCart, loadUser }) {
  const [order, setOrder] = useState(null)
  const [news, setNews] = useState(null) // said in the talk box
  const [isPlacing, setIsPlacing] = useState(false)

  // The preview of the chat is used while it is still true. Else a new one is made.
  async function read(chat) {
    const cart = await loadCart()
    if (cart.items.length === 0) return { cart, isEmpty: true }
    const more = await otherDishes(cart)
    const inChat = messageOf(pageFromChat(chat))
    if (inChat) {
      const preview = await callServer('GET', `/api/previews/${inChat.id}`)
      const isOpen = !preview.problem && !preview.order_id && !preview.replaced_by
      if (isOpen) return { cart, more, preview, message: inChat }
    }
    return { cart, more, ...(await makePreview()) }
  }

  // Plus and minus. An older preview stops working by itself: the cart has a new version.
  async function setQuantity(line, quantity) {
    setNews(null)
    const cart = await callServer('POST', '/api/cart/quantity', { dish_id: line.dish.id, quantity })
    await loadCart()
    if (cart.items.length === 0) return setOrder({ cart, isEmpty: true })
    setOrder({ cart, more: await otherDishes(cart), ...(await makePreview()) })
  }

  // The first yes, for a missing address or another city. The server makes a new preview with it.
  async function giveAddress(address) {
    const body = { address_text: address }
    const preview = await callServer('POST', `/api/previews/${order.preview.confirmation_id}/address`, body)
    await loadUser() // a home address is saved in the profile too
    setNews(null)
    setOrder({ ...order, preview })
  }

  const askForAnotherAddress = async () => setOrder({ ...order, ...(await makePreview()) })

  // The yes. Gives { orderId, chat }, or { chat } when the server asks once more.
  async function place(chat) {
    setIsPlacing(true)
    setNews(null)
    try {
      if (!order.message) {
        const placed = await callServer('POST', `/api/previews/${order.preview.confirmation_id}/approve`)
        return { orderId: placed.order_id }
      }
      const body = { message_id: order.message.messageId }
      const newChat = await callServer('POST', '/api/chat/confirm', body)
      const answer = pageFromChat(newChat)
      if (answer.show === 'status') return { orderId: answer.orderId, chat: newChat }
      setOrder({ ...order, message: messageOf(answer) })
      return { chat: newChat }
    } catch (error) {
      // Something changed meanwhile. The page shows the order as it is now, and nothing is placed
      // before another tap.
      setOrder(await read(chat))
      setNews(error.message)
      return {}
    } finally {
      setIsPlacing(false)
    }
  }

  return { order, set: setOrder, read, setQuantity, giveAddress, askForAnotherAddress, place, isPlacing, news, setNews }
}

const messageOf = ({ preview, line }) => preview && { ...preview, why: line }

async function makePreview() {
  try {
    return { preview: await callServer('POST', '/api/previews'), message: null, problem: null }
  } catch (problem) {
    return { preview: null, message: null, problem }
  }
}

// The best rated dishes of the same restaurant, each name once, and none that is in the cart.
async function otherDishes({ restaurant, items }) {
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
