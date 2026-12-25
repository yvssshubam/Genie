import { useState } from 'react'
import { callServer } from './api.js'
import { readCurrentLocation } from './currentLocation.js'
import PlaceFields from './PlaceFields.jsx'

// The delivery place on the setup page: the current location first, or a city from the list.
export default function FirstPlace({ cities, place, setPlace }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  async function findMe() {
    setBusy(true)
    setNote('Finding your location...')
    const location = await readCurrentLocation()
    if (location) {
      try {
        const { city } = await callServer('POST', '/api/profile/nearest-city', location)
        setPlace((old) => ({ ...old, city, point: 'device', ...location }))
        setNote(`You are in ${city}. We will use your current location to measure delivery time.`)
      } catch (error) {
        setNote(error.message) // for example: Twiggy delivers only in these six cities
      }
    } else {
      setNote('We could not get your location. Please choose your city below.')
    }
    setBusy(false)
  }

  function change(newPlace) {
    // A city picked by hand wins: the current location may be somewhere else.
    if (newPlace.city !== place.city) {
      setPlace({ ...newPlace, point: 'default' })
      setNote('')
    } else {
      setPlace(newPlace)
    }
  }

  return (
    <>
      <h2 className="section-title">Where should we deliver?</h2>
      <button type="button" className="btn-second" disabled={busy} onClick={findMe}>
        Use my current location
      </button>
      <p className="small" role="status">
        {note}
      </p>
      <p className="small">Or choose your city:</p>
      <PlaceFields cities={cities} place={place} setPlace={change} />
    </>
  )
}
