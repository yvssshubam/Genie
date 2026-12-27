import { useEffect, useState } from 'react'
import { callServer, within } from '../api.js'
import { hasWritten, rememberWritten } from './written.js'

const PATIENCE = 5000 // milliseconds. A late offer would only move the page
const ASK_AGAIN = 30 * 60_000 // the menu can stay open for hours, and the rain stops

// "It's raining in Mumbai. Something spicy?" The server decides if there is an offer. This asks only
// after the page is there, so nothing waits for it. Without an answer there is no offer and no error.
//
// isWanted: the first menu page is open, and no order is on its way.
// end(): the person tapped it or wrote a message, so it doesn't come back in this visit.
export function useWeatherOffer({ isWanted, profile }) {
  const [offer, setOffer] = useState(null) // { reason, city, degrees, wish }
  const [isOver, setIsOver] = useState(hasWritten)
  const mustAsk = isWanted && !isOver

  useEffect(() => {
    if (!mustAsk) return
    let isGone = false
    const ask = () =>
      within(PATIENCE, callServer('GET', '/api/menu/weather'))
        .catch(() => null)
        .then((newOffer) => !isGone && setOffer(newOffer))
    ask()
    const timer = setInterval(ask, ASK_AGAIN)
    return () => {
      isGone = true
      clearInterval(timer)
    }
  }, [mustAsk, profile])

  function end() {
    rememberWritten(true)
    setIsOver(true)
  }

  return { offer: mustAsk ? offer : null, end }
}
