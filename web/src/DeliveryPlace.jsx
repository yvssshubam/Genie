import { useState } from 'react'
import { readCurrentLocation } from './currentLocation.js'
import PlaceFields from './PlaceFields.jsx'

// City, address and "Use my current location", for the food rules page.
export default function DeliveryPlace({ cities, place, setPlace }) {
  const [note, setNote] = useState('')

  async function findMe() {
    setNote('Finding your location...')
    const location = await readCurrentLocation()
    if (!location) {
      setNote('We could not get your location. The saved one stays as it is.')
      return
    }
    setPlace((old) => ({ ...old, point: 'device', ...location }))
    setNote('We will use your current location to measure delivery time.')
  }

  return (
    <>
      <PlaceFields cities={cities} place={place} setPlace={setPlace} />
      <button type="button" onClick={findMe}>
        Use my current location
      </button>
      <p role="status">{note}</p>
    </>
  )
}

// Shown when the current location is in another city than the one that was picked.
export function WhichCity({ problem, onAnswer }) {
  return (
    <div role="alert">
      <p>{problem.message}</p>
      <button type="button" onClick={() => onAnswer(problem.location_city, true)}>
        {problem.location_city}, where I am now
      </button>{' '}
      <button type="button" onClick={() => onAnswer(problem.picked_city, false)}>
        {problem.picked_city}
      </button>
    </div>
  )
}
