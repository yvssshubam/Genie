import { useState } from 'react'
import { callServer } from '../api.js'
import DeliveryPlace from '../DeliveryPlace.jsx'
import NameField from '../NameField.jsx'
import Problem from '../Problem.jsx'
import { rulesFrom, rulesToSend } from '../rules.js'
import RulesFields from '../RulesFields.jsx'
import { placeToSend, usePlaceForm } from '../usePlaceForm.js'

export default function FoodRules({ choices, user, loadUser, setProfile }) {
  return (
    <>
      <h1>My food rules</h1>
      <RulesForm choices={choices} user={user} loadUser={loadUser} />
      <PlaceForm choices={choices} profile={user.profile} setProfile={setProfile} />
    </>
  )
}

function RulesForm({ choices, user, loadUser }) {
  const { profile } = user
  const [name, setName] = useState(user.name)
  const [rules, setRules] = useState(rulesFrom(profile, choices))
  const [problem, setProblem] = useState(null)
  const [done, setDone] = useState(false)

  async function save(event) {
    event.preventDefault()
    setProblem(null)
    setDone(false)
    try {
      await callServer('PUT', '/api/profile/food-rules', { name, ...rulesToSend(rules) })
      const saved = await loadUser()
      setName(saved.name)
      setRules(rulesFrom(saved.profile, choices)) // "curd" becomes the tick at Dairy
      setDone(true)
    } catch (error) {
      setProblem(error)
    }
  }

  return (
    <form onSubmit={save}>
      <NameField name={name} setName={setName} />
      <RulesFields
        choices={choices}
        rules={rules}
        setRules={setRules}
        allergyNote={profile.allergens === null && "You haven't told us about any allergies."}
      />
      {profile.other_allergies.length > 0 && (
        <p>
          Restaurants do not list {profile.other_allergies.join(', ')}, so we cannot check for it.
          Dishes are blocked while it is in your rules.
        </p>
      )}
      <Problem problem={problem} />
      <button>Save food rules</button>
      <p role="status">{done && 'Food rules saved.'}</p>
    </form>
  )
}

function PlaceForm({ choices, profile, setProfile }) {
  const [done, setDone] = useState(false)
  const start = { city: profile.city, address_text: profile.address_text ?? '', point: 'keep' }
  const form = usePlaceForm(start, async (place, clearCart) => {
    setDone(false)
    const body = { ...placeToSend(place), clear_cart: clearCart }
    setProfile(await callServer('PUT', '/api/profile/location', body))
    setDone(true)
  })

  return (
    <form onSubmit={form.onSubmit}>
      <h2>Delivery place</h2>
      <DeliveryPlace
        cities={choices.cities}
        place={form.place}
        setPlace={form.setPlace}
      />
      <p>{profile.delivery_note ?? 'Delivery time is measured from your saved location.'}</p>
      <Problem
        problem={form.problem}
        onAnswerCity={form.answerCity}
        onAnswerClearCart={form.answerClearCart}
      />
      <button disabled={form.busy}>Save delivery place</button>
      <p role="status">{done && 'Delivery place saved.'}</p>
    </form>
  )
}
