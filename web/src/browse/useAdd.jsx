import { useState } from 'react'
import { callServer } from '../api.js'
import { AskWindow } from '../pieces/SmallPieces.jsx'
import { splitName } from '../pieces/splitName.js'

// Add, plus and minus on the Browse side. The server checks each dish again. When the cart has food
// from another restaurant, a small window asks first.
export function useAdd({ cart, setCart }) {
  const [problem, setProblem] = useState(null)
  const [asking, setAsking] = useState(null) // { dish, error }
  const [busy, setBusy] = useState(false)

  async function change(path, body, dish) {
    if (busy) return
    setBusy(true)
    setProblem(null)
    try {
      setCart(await callServer('POST', path, body))
      setAsking(null)
    } catch (error) {
      if (error.code === 'CART_RESTAURANT_CONFLICT') setAsking({ dish, error })
      else setProblem(error)
    }
    setBusy(false)
  }

  const add = (dish, replaceCart = false) =>
    change('/api/cart/add', { dish_id: dish.id, replace_cart: replaceCart }, dish)
  const setQuantity = (dish, quantity) =>
    change('/api/cart/quantity', { dish_id: dish.id, quantity }, dish)
  const quantityOf = (dish) => cart?.items.find((item) => item.dish_id === dish.id)?.quantity ?? 0

  const question = asking && (
    <AskWindow
      title="Start a new order?"
      text={
        `Your order is from ${asking.error.cart_restaurant}. One order comes from one restaurant, so ` +
        `${splitName(asking.dish.name).name} from ${asking.error.new_restaurant} starts a new one.`
      }
      yes="Start a new order"
      no="Keep my order"
      onYes={() => add(asking.dish, true)}
      onNo={() => setAsking(null)}
    />
  )
  return { add, setQuantity, quantityOf, problem, question }
}
