import { useState } from 'react'

// What the server needs to know about a place. Coordinates are sent only when they were just read.
export function placeToSend(place) {
  const { city, address_text, point, lat, lng } = place
  return point === 'device' ? { city, address_text, point, lat, lng } : { city, address_text, point }
}

// Sends a form that holds a delivery place, and handles the questions the server may ask.
// send(place, clearCart) calls the server.
export function usePlaceForm(startPlace, send) {
  const [place, setPlace] = useState(startPlace)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(newPlace, clearCart = false) {
    setBusy(true)
    setProblem(null)
    try {
      await send(newPlace, clearCart)
      setPlace({ ...newPlace, point: startPlace.point }) // the current location is used once
    } catch (error) {
      setProblem(error)
      // The location can't be used, so the next try goes without it.
      if (error.code === 'OUTSIDE_DELIVERY_AREA') setPlace({ ...newPlace, point: startPlace.point })
    } finally {
      setBusy(false)
    }
  }

  // The answer to "Which city should we use?" is sent straight away.
  function answerCity(city, useDevice) {
    const newPlace = { ...place, city, point: useDevice ? 'device' : startPlace.point }
    setPlace(newPlace)
    submit(newPlace)
  }

  // The answer to "Clear your cart and switch?". A no changes nothing.
  function answerClearCart(isYes) {
    if (isYes) {
      submit(place, true)
    } else {
      setPlace(startPlace)
      setProblem(null)
    }
  }

  function onSubmit(event) {
    event.preventDefault()
    submit(place)
  }

  return { place, setPlace, problem, busy, onSubmit, answerCity, answerClearCart }
}
