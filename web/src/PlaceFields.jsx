// City and address. Used on the setup page and on the food rules page.
export default function PlaceFields({ cities, place, setPlace }) {
  return (
    <>
      <label className="field">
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
      <label className="field">
        Address (you can leave this empty until your first order)
        <input
          maxLength={300}
          autoComplete="street-address"
          placeholder="House, street, landmark"
          value={place.address_text}
          onChange={(event) => setPlace({ ...place, address_text: event.target.value })}
        />
      </label>
    </>
  )
}
