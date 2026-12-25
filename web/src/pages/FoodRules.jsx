import { useState } from 'react'
import { callServer } from '../api.js'
import DeliveryPlace from '../DeliveryPlace.jsx'
import Link from '../Link.jsx'
import NameField from '../NameField.jsx'
import Problem from '../Problem.jsx'
import { rulesFrom, rulesToSend } from '../rules.js'
import RulesFields from '../RulesFields.jsx'
import { placeToSend, usePlaceForm } from '../usePlaceForm.js'

export default function FoodRules({ choices, user, loadUser, setProfile, onLogOut }) {
  return (
    <div className="stack narrow">
      <h1 className="page-title">My food rules</h1>
      <RulesForm choices={choices} user={user} loadUser={loadUser} />
      <PlaceForm choices={choices} profile={user.profile} setProfile={setProfile} />
      <section className="stack rule-above">
        <h2 className="section-title">Do you use Claude or Cursor?</h2>
        <Link className="btn-second" to="/keys">
          Order from there
        </Link>
      </section>
      <section className="stack rule-above">
        <p className="small">
          {user.email ? `Logged in as ${user.email}` : 'This is the demo. There is no way back to it after you log out.'}
        </p>
        <button type="button" className="btn-second" onClick={onLogOut}>
          Log out
        </button>
      </section>
    </div>
  )
}

function RulesForm({ choices, user, loadUser }) {
  const [name, setName] = useState(user.name)
  const [rules, setRules] = useState(rulesFrom(user.profile))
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
      setRules(rulesFrom(saved.profile))
      setDone(true)
    } catch (error) {
      setProblem(error)
    }
  }

  return (
    <form className="stack" onSubmit={save}>
      <NameField name={name} setName={setName} />
      <RulesFields choices={choices} rules={rules} setRules={setRules} />
      <Problem problem={problem} />
      <button className="btn">Save food rules</button>
      <p className="small" role="status">{done && 'Food rules saved.'}</p>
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
    <form className="stack rule-above" onSubmit={form.onSubmit}>
      <h2 className="section-title">Delivery place</h2>
      <DeliveryPlace
        cities={choices.cities}
        place={form.place}
        setPlace={form.setPlace}
      />
      <p className="small">{profile.delivery_note ?? 'Delivery time is measured from your saved location.'}</p>
      <Problem
        problem={form.problem}
        onAnswerCity={form.answerCity}
        onAnswerClearCart={form.answerClearCart}
      />
      <button className="btn" disabled={form.busy}>
        Save delivery place
      </button>
      <p className="small" role="status">{done && 'Delivery place saved.'}</p>
    </form>
  )
}
