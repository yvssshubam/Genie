import { useState } from 'react'
import { callServer } from './api.js'
import { readCurrentLocation } from './currentLocation.js'

// "Find me" beside the city. change({ city, point }) puts the answer into the form.
export function useFindMe(change) {
  const [note, setNote] = useState('')

  async function start() {
    setNote('Finding you…')
    const point = await readCurrentLocation()
    if (!point) return setNote('We could not get your location. Please choose your city.')
    try {
      const { city } = await callServer('POST', '/api/profile/nearest-city', point)
      change({ city, point })
      setNote(`You are in ${city}. We will measure the delivery time from where you are now.`)
    } catch (error) {
      setNote(error.message) // for example: Twiggy delivers only in these six cities
    }
  }

  // A city picked by hand wins: the person may order for another place.
  function forget(part) {
    if (!part.city) return part
    setNote('')
    return { ...part, point: null }
  }

  return { note, start, forget }
}
