import { useEffect, useRef, useState } from 'react'
import { askWeather } from './askWeather.js'
import { hasWritten, rememberWritten } from './written.js'

const GRACE = 1200 // milliseconds that the heading waits for the weather, after the page is there
const ASK_AGAIN = 30 * 60_000 // the menu can stay open for hours, and the rain stops

// "It's raining in Mumbai. Something spicy?" The server decides if there is an offer.
//
// The offer is the heading of the first page, or else the line for the time of day is. So that one
// never turns into the other in front of the person, the heading is decided once each time the page
// is opened: with the answer, or after GRACE without one. Until then its place stays empty
// (isWaiting). An answer that comes later is kept for the next time the page is opened. App.jsx asks
// together with the first page (`early`), so the answer is mostly here before the menu opens.
//
// isWanted: the first menu page is open.
// isBlocked: an order is on its way, or the box has something else to say.
// end(): the person tapped it or wrote a message, so it doesn't come back in this visit.
export function useWeatherOffer({ isWanted, isBlocked, profile, early }) {
  const [offer, setOffer] = useState(undefined) // { reason, city, degrees, wish }. null: none. undefined: not decided
  const [isOver, setIsOver] = useState(hasWritten)
  const firstAnswer = useRef(early)
  const checkedFor = useRef(profile)
  const isOpen = isWanted && !isOver

  useEffect(() => {
    if (!isOpen) return
    const answer = !isBlocked && firstAnswer.current
    firstAnswer.current = null
    // An offer was checked with the food rules of that moment, so new rules end it.
    if (isBlocked || checkedFor.current !== profile) setOffer(null)
    checkedFor.current = profile
    if (isBlocked) return

    let isGone = false
    let newest // undefined: no answer yet
    const decide = (one) => setOffer((old) => (old === undefined ? one : old))
    ;(answer || askWeather()).then((one) => {
      if (isGone) return
      newest = one
      decide(one)
    })
    const deadline = setTimeout(() => decide(null), GRACE)
    const timer = setInterval(async () => {
      const one = await askWeather()
      if (isGone) return
      newest = one
      setOffer(one)
    }, ASK_AGAIN)
    return () => {
      isGone = true
      clearTimeout(deadline)
      clearInterval(timer)
      if (newest !== undefined) setOffer(newest)
    }
  }, [isOpen, isBlocked, profile])

  function end() {
    rememberWritten(true)
    setIsOver(true)
  }

  const isOn = isOpen && !isBlocked
  return { offer: isOn && offer ? offer : null, isWaiting: isOn && offer === undefined, end }
}
