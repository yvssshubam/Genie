import { useState } from 'react'
import { callServer } from '../api.js'
import FirstPlace from '../FirstPlace.jsx'
import NameField from '../NameField.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'
import { rulesFrom, rulesToSend } from '../rules.js'
import RulesFields from '../RulesFields.jsx'
import { placeToSend } from '../usePlaceForm.js'

// The page after sign-up. Someone who leaves it comes back here at the next login.
export default function SetUpProfile({ choices, loadUser }) {
  const [name, setName] = useState('')
  const [rules, setRules] = useState(rulesFrom(null, choices))
  const [place, setPlace] = useState({ city: '', address_text: '', point: 'default' })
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
    <form onSubmit={save}>
      <h1>Set up your profile</h1>
      <NameField name={name} setName={setName} />
      <FirstPlace cities={choices.cities} place={place} setPlace={setPlace} />
      <RulesFields
        choices={choices}
        rules={rules}
        setRules={setRules}
        allergyNote="You can skip this. Then no dish is blocked because of an allergy."
      />
      <Problem problem={problem} />
      <button disabled={busy}>Save my profile</button>
    </form>
  )
}
