import { useState } from 'react'
import PlaceFields from './PlaceFields.jsx'

// City, address and "Use my current location", for the food rules page.
export default function DeliveryPlace({ cities, place, setPlace }) {
  const [note, setNote] = useState('')

  function noLocation() {
    setNote('We could not get your location. The saved one stays as it is.')
  }

  // The browser asks for permission here, so this runs only when the button is tapped.
  function readLocation() {
    if (!navigator.geolocation) return noLocation()
    setNote('Finding your location...')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPlace((old) => ({ ...old, point: 'device', lat: coords.latitude, lng: coords.longitude }))
        setNote('We will use your current location to measure delivery time.')
      },
      noLocation,
      { timeout: 10000 },
    )
  }

  return (
    <>
      <PlaceFields cities={cities} place={place} setPlace={setPlace} />
      <button type="button" onClick={readLocation}>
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
