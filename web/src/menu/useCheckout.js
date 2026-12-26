import { useState } from 'react'
import { callServer } from '../api.js'
import { pageFromChat } from '../chat/pageFromChat.js'
import { inDoubt, makePreview, messageOf, otherDishes, readOrder } from './readOrder.js'

// The order on the checkout page. The server checks the whole cart and saves an exact copy, the
// preview. Only a yes to that copy places the order.
//
// order: { cart, preview, message, more, problem }
//   message   { messageId, asksAgain, why } when the preview comes from the chat. Then the chat's own
//             confirm button is used, which asks a second time for an expensive order. `why` is in
//             the chat's words: only the chat knows a limit such as "under 300"
//   more      other dishes of the same restaurant
//   problem   why the cart can't be ordered. Then there is no preview
//   isChecking  see orderNow() and inDoubt() in readOrder.js
export function useCheckout({ loadCart, loadUser }) {
  const read = (chat) => readOrder({ chat, loadCart })
  const [order, setOrder] = useState(null)
  const [news, setNews] = useState(null) // said in the talk box
  const [isPlacing, setIsPlacing] = useState(false)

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

  const doubt = () => setOrder(inDoubt)

  return { order, set: setOrder, doubt, read, setQuantity, giveAddress, askForAnotherAddress, place, isPlacing, news, setNews }
}
