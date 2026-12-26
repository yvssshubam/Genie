// After each answer of Genie: which page belongs to it, and what has to be read again.
// `path` is the page that is open now, and `shown` is the order on the checkout page.
import { pageFromChat } from '../chat/pageFromChat.js'
import { keepTrying } from '../keepTrying.js'
import { inDoubt, readOrder } from './readOrder.js'

export async function afterAnswer({ chat, path, shown, loadCart, loadOrders }) {
  const next = pageFromChat(chat)
  const isCart = path === '/cart'
  loadOrders().catch(() => {}) // Genie can also cancel one: the top bar shows those on their way
  if (next.show === 'checkout' || (isCart && next.show !== 'status' && !next.isNewList)) {
    // The answer may have changed the cart. If the order can't be read now, the answer still shows,
    // but the old order can't be placed, and the page tries again.
    const isNew = next.show === 'checkout'
    const order = await readOrder({ chat, shown: isNew ? undefined : shown, loadCart }).catch(() =>
      isCart ? inDoubt(shown) : null,
    )
    const hadDishes = isNew || Boolean(shown && !shown.isEmpty)
    if (order?.isEmpty && hadDishes) return { path: '/', order: null, isEmptyNow: true, looksTheSame: path === '/' }
    return { path: '/cart', order, looksTheSame: isCart }
  }
  keepTrying(loadCart, { times: 3 }).catch(() => {})
  if (next.show === 'status') return { path: `/orders/${next.orderId}`, order: null, looksTheSame: false }
  const looksTheSame = !next.isNewList && (path === '/chat' || (path === '/' && next.show === 'menu'))
  return { path: '/chat', order: null, looksTheSame }
}
