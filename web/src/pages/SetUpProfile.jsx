import { useState } from 'react'
import { callServer } from '../api.js'
import FirstPlace from '../FirstPlace.jsx'
import NameField from '../NameField.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'
import { rulesFrom, rulesToSend } from '../rules.js'
import RulesFields from '../RulesFields.jsx'
import { placeToSend } from '../usePlaceForm.js'

// What the demo fills in. Nothing is saved before the visitor has seen it and tapped the button.
const DEMO_RULES = { diet: 'veg', allergens: ['peanut'], noAllergies: false, budget: '' }
const DEMO_PLACE = { city: 'Bengaluru', address_text: '12 Test Street, Indiranagar', point: 'default' }

// The page after sign-up. Someone who leaves it comes back here at the next login.
export default function SetUpProfile({ choices, user, loadUser }) {
  const isDemo = user.email === null
  const [name, setName] = useState(user.name ?? '')
  const [rules, setRules] = useState(isDemo ? DEMO_RULES : rulesFrom(null))
  const [place, setPlace] = useState(
    isDemo ? DEMO_PLACE : { city: '', address_text: '', point: 'default' },
  )
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      const body = { name, ...rulesToSend(rules), ...placeToSend(place) }
      await callServer('POST', '/api/profile/setup', body)
      await loadUser()
      goTo('/')
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  return (
    <form className="stack" onSubmit={save}>
      <h1 className="page-title">Set up your profile</h1>
      {isDemo && (
        <p className="problem">
          This is the demo, and we filled in an example: vegetarian, with a peanut allergy. Change what
          you like, then save. Genie leaves out every dish that doesn&apos;t fit.
        </p>
      )}
      <NameField name={name} setName={setName} />
      <FirstPlace cities={choices.cities} place={place} setPlace={setPlace} />
      <RulesFields choices={choices} rules={rules} setRules={setRules} />
      <Problem problem={problem} />
      <button className="btn" disabled={busy}>Save my profile</button>
    </form>
  )
}
