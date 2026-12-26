// After each answer of Genie: which page belongs to it, and what has to be read again.
// `path` is the page that is open now, and `shown` is the order on the checkout page.
import { pageFromChat } from '../chat/pageFromChat.js'
import { readOrder } from './readOrder.js'

export async function afterAnswer({ chat, path, shown, loadCart, loadOrders }) {
  const next = pageFromChat(chat)
  loadOrders().catch(() => {}) // Genie can also cancel one: the top bar shows those on their way
  if (next.show === 'checkout') {
    const order = await readOrder({ chat, loadCart })
    return { path: '/cart', order, looksTheSame: path === '/cart' }
  }
  if (path === '/cart' && next.show !== 'status' && !next.isNewList) {
    // The page stays open, and the answer may have changed the cart. If the order can't be read now,
    // the answer still shows, and orderNow() keeps an old order from being placed.
    const order = await readOrder({ chat, shown, loadCart }).catch(() => shown)
    return { path, order, looksTheSame: true }
  }
  loadCart().catch(() => {})
  if (next.show === 'status') return { path: `/orders/${next.orderId}`, order: null, looksTheSame: false }
  const looksTheSame = !next.isNewList && (path === '/chat' || (path === '/' && next.show === 'menu'))
  return { path: '/chat', order: null, looksTheSame }
}
