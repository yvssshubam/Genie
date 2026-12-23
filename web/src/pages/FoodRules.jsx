import { useState } from 'react'
import { callServer } from '../api.js'
import DeliveryPlace from '../DeliveryPlace.jsx'
import Problem from '../Problem.jsx'
import { placeToSend, usePlaceForm } from '../usePlaceForm.js'

export default function FoodRules({ choices, profile, setProfile }) {
  return (
    <>
      <h1>My food rules</h1>
      <RulesForm choices={choices} profile={profile} setProfile={setProfile} />
      <PlaceForm choices={choices} profile={profile} setProfile={setProfile} />
    </>
  )
}

function RulesForm({ choices, profile, setProfile }) {
  // Nothing is ticked for a new user: diet and "no allergies" are never assumed.
  const saved = profile.allergens
  const [diet, setDiet] = useState(profile.diet)
  const [allergens, setAllergens] = useState(saved ?? [])
  const [others, setOthers] = useState(profile.other_allergies.join(', '))
  const [noAllergies, setNoAllergies] = useState(
    saved !== null && saved.length === 0 && profile.other_allergies.length === 0,
  )
  const [budget, setBudget] = useState(profile.budget ?? '')
  const [problem, setProblem] = useState(null)
  const [done, setDone] = useState(false)

  function toggle(name) {
    setAllergens(
      allergens.includes(name) ? allergens.filter((item) => item !== name) : [...allergens, name],
    )
  }

  async function save(event) {
    event.preventDefault()
    setProblem(null)
    setDone(false)
    try {
      const answer = await callServer('PUT', '/api/profile/food-rules', {
        diet,
        no_allergies: noAllergies,
        allergies: noAllergies ? [] : [...allergens, others],
        budget: budget === '' ? null : Number(budget),
      })
      setProfile(answer)
      // Show what the server understood: "curd" becomes the tick at Dairy.
      setAllergens(answer.allergens)
      setOthers(answer.other_allergies.join(', '))
      setDone(true)
    } catch (error) {
      setProblem(error)
    }
  }

  return (
    <form onSubmit={save}>
      <fieldset>
        <legend>What do you eat?</legend>
        {choices.diets.map(({ value, label }) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name="diet"
              required
              checked={diet === value}
              onChange={() => setDiet(value)}
            />
            {label}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>What are you allergic to?</legend>
        <label className="choice">
          <input
            type="checkbox"
            checked={noAllergies}
            onChange={() => setNoAllergies(!noAllergies)}
          />
          I have no allergies
        </label>
        {choices.allergens.map(({ value, label }) => (
          <label key={value} className="choice">
            <input
              type="checkbox"
              disabled={noAllergies}
              checked={!noAllergies && allergens.includes(value)}
              onChange={() => toggle(value)}
            />
            {label}
          </label>
        ))}
        <label>
          Anything else
          <input
            maxLength={100}
            disabled={noAllergies}
            placeholder="For example: sesame, mustard"
            value={noAllergies ? '' : others}
            onChange={(event) => setOthers(event.target.value)}
          />
        </label>
        {profile.other_allergies.length > 0 && (
          <p>
            Restaurants do not list {profile.other_allergies.join(', ')}, so we cannot check for it.
            Dishes are blocked while it is in your rules.
          </p>
        )}
      </fieldset>
      <label>
        Usual budget for one order, in ₹ (you can leave this empty)
        <input
          type="number"
          min="1"
          step="1"
          value={budget}
          onChange={(event) => setBudget(event.target.value)}
        />
      </label>
      <Problem problem={problem} />
      <button>Save food rules</button>
      <p role="status">{done && 'Food rules saved.'}</p>
    </form>
  )
}

function PlaceForm({ choices, profile, setProfile }) {
  const [done, setDone] = useState(false)
  const start = { city: profile.city, address_text: profile.address_text, point: 'keep' }
  const form = usePlaceForm(start, async (place) => {
    setDone(false)
    setProfile(await callServer('PUT', '/api/profile/location', placeToSend(place)))
    setDone(true)
  })

  return (
    <form onSubmit={form.onSubmit}>
      <h2>Delivery place</h2>
      <DeliveryPlace
        cities={choices.cities}
        place={form.place}
        setPlace={form.setPlace}
        pointWithoutDevice="keep"
      />
      <p>{profile.delivery_note ?? 'Delivery time is measured from your saved location.'}</p>
      <Problem problem={form.problem} onAnswerCity={form.answerCity} />
      <button disabled={form.busy}>Save delivery place</button>
      <p role="status">{done && 'Delivery place saved.'}</p>
    </form>
  )
}
