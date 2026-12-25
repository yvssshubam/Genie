import { useCallback, useEffect, useState } from 'react'
import { callServer } from './api.js'
import { isLive } from './orderStatus.js'

const EVERY = 20_000

// The orders that are on their way, the newest first, for the minutes in the top bar.
export function useLiveOrders(isOn) {
  const [orders, setOrders] = useState([])
  const now = useNow(EVERY)

  const load = useCallback(async () => {
    const answer = await callServer('GET', '/api/orders')
    setOrders(answer.orders.filter(isLive))
  }, [])

  // The first time, and then only while something is on its way.
  const isWaiting = orders.length > 0
  useEffect(() => {
    if (!isOn) return
    const update = () => load().catch(() => {}) // the pages that need orders say it themselves
    update()
    if (!isWaiting) return
    const timer = setInterval(update, EVERY * 2)
    return () => clearInterval(timer)
  }, [isOn, isWaiting, load])

  return { live: isOn ? orders : [], now, loadOrders: load }
}

export function useNow(milliseconds) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), milliseconds)
    return () => clearInterval(timer)
  }, [milliseconds])
  return now
}
