import { useState } from 'react'

// City, address and "Use my current location". Used at sign-up and on the food rules page.
// "point" is what to go back to when there is no current location: "default" or "keep".
export default function DeliveryPlace({ cities, place, setPlace, pointWithoutDevice }) {
  const [note, setNote] = useState('')

  function noLocation() {
    setNote(
      pointWithoutDevice === 'default'
        ? 'We could not get your location. We will measure delivery time from the centre of your city.'
        : 'We could not get your location. The saved one stays as it is.',
    )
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
      <label>
        City
        <select
          required
          value={place.city}
          onChange={(event) => setPlace({ ...place, city: event.target.value })}
        >
          <option value="">Choose a city</option>
          {cities.map((city) => (
            <option key={city}>{city}</option>
          ))}
        </select>
      </label>
      <label>
        Address
        <input
          required
          maxLength={300}
          autoComplete="street-address"
          placeholder="House, street, landmark"
          value={place.address_text}
          onChange={(event) => setPlace({ ...place, address_text: event.target.value })}
        />
      </label>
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
