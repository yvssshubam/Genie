import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { callServer } from './api.js'
import { followOrders } from './followOrders.js'
import { isLive } from './orderStatus.js'
import { addUpdates, NO_UPDATES, withoutLines } from './orderUpdates.js'
import { useIsVisible } from './useIsVisible.js'

const EVERY = 20_000

// The orders of this person, for every page: `live` are those on their way (the newest first), `all`
// also has those of the last days, and `lines` is what the chat says about them.
export function useLiveOrders(isOn) {
  const [updates, setUpdates] = useState(NO_UPDATES)
  const [isLost, setIsLost] = useState(false) // the last answer didn't come, so we may not know an order
  const isVisible = useIsVisible()
  const now = useNow(EVERY)

  // Someone else may log in on this page. A late answer for the person before must not count then.
  const visit = useRef(0)
  useEffect(
    () => () => {
      visit.current += 1
      setUpdates(NO_UPDATES)
      setIsLost(false)
    },
    [isOn],
  )

  const load = useCallback(async () => {
    const asked = visit.current
    try {
      const { orders } = await callServer('GET', '/api/orders/updates')
      if (asked !== visit.current) return
      setUpdates((known) => addUpdates(known, orders))
      setIsLost(false)
    } catch (error) {
      if (asked === visit.current) setIsLost(error.code !== 'NOT_LOGGED_IN')
      throw error
    }
  }, [])

  // The first time, and each time the person comes back to this tab.
  useEffect(() => {
    if (isOn && isVisible) load().catch(() => {}) // the pages that need orders say it themselves
  }, [isOn, isVisible, load])

  // The stream is open only while something is on its way and somebody can see it.
  const live = useMemo(() => updates.orders.filter(isLive), [updates])
  const isFollowing = isOn && isVisible && (live.length > 0 || isLost)
  useEffect(() => {
    const onAnswer = ({ orders }) => setUpdates((known) => addUpdates(known, orders))
    if (isFollowing) return followOrders({ onAnswer, ask: load })
  }, [isFollowing, load])

  const clearLines = useCallback(() => setUpdates(withoutLines), [])
  return { live, all: updates.orders, lines: updates.lines, now, loadOrders: load, clearLines }
}

export function useNow(milliseconds) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), milliseconds)
    return () => clearInterval(timer)
  }, [milliseconds])
  return now
}
