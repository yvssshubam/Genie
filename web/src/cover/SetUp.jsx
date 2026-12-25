import { useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import Cover from '../pieces/Cover.jsx'
import FoodRules, { Field } from '../pieces/FoodRules.jsx'
import { emptyRules, placeOf, rulesOf } from '../rules.js'
import { useFindMe } from '../useFindMe.js'
import FormProblem from './FormProblem.jsx'
import { useForm } from './useForm.js'

// What the demo fills in. Nothing is saved before the visitor has seen it and tapped the button.
const PRIYA = {
  ...emptyRules,
  diet: 'Vegetarian',
  allergies: ['Peanut'],
  city: 'Bengaluru',
  budget: '500',
  address: '12 Test Street, Indiranagar',
}

// The food rules, on the cover. Someone who leaves this page comes back to it at the next login.
export default function SetUp({ choices, user, newName, openTheMenu, onLogOut }) {
  const isDemo = user.email === null
  const knownName = isDemo ? 'Priya' : newName || user.name
  const [name, setName] = useState(knownName ?? '')
  const [rules, setRules] = useState(isDemo ? PRIYA : emptyRules)
  const [note, setNote] = useState('')
  const change = (part) => setRules((old) => ({ ...old, ...part }))
  const findMe = useFindMe(change)

  const form = useForm(async () => {
    if (!rules.diet) throw { message: 'Please choose what you eat.' }
    const body = { name, ...rulesOf(rules, choices), ...placeOf(rules, 'default') }
    await callServer('POST', '/api/profile/setup', body)
    await openTheMenu()
  })

  async function signUp() {
    await onLogOut()
    goTo('/signup')
  }

  const demoNote = 'A sample guest. Change anything.'
  const title = knownName ? `Hello, ${knownName}` : 'Hello'
  return (
    <Cover
      title={isDemo ? 'Meet Priya' : title}
      note={note || (isDemo && demoNote)}
      corner={isDemo ? { label: 'Sign up', onClick: signUp } : { label: 'Log out', onClick: onLogOut }}
      onBrowse={() => setNote('First tell me what you eat. Then you can browse.')}
    >
      <form className="cover-form" onSubmit={form.onSubmit}>
        {!knownName && (
          <Field label="Your name" autoComplete="given-name" maxLength={50} required value={name} onChange={setName} />
        )}
        <FoodRules
          rules={rules}
          cities={choices.cities}
          onChange={(part) => change(findMe.forget(part))}
          canSkip
          onFindMe={findMe.start}
          placeNote={findMe.note}
        />
        <FormProblem problem={form.problem} />
        <button className="main-button" disabled={form.busy}>
          Open the menu
        </button>
      </form>
    </Cover>
  )
}
