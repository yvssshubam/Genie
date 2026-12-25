import { useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import Cover from '../pieces/Cover.jsx'
import { Field } from '../pieces/FoodRules.jsx'
import FormProblem from './FormProblem.jsx'
import { useForm } from './useForm.js'

// For an account from before we asked for a name. App shows it instead of any other page, and
// afterwards the page the person wanted, such as an approval link.
export default function AskName({ loadUser }) {
  const [name, setName] = useState('')
  const form = useForm(async () => {
    await callServer('PUT', '/api/profile/name', { name })
    await loadUser()
  })
  return (
    <Cover title="What is your name?" onBrowse={() => goTo('/restaurants')}>
      <form className="cover-form" onSubmit={form.onSubmit}>
        <Field label="Your name" autoComplete="given-name" maxLength={50} required value={name} onChange={setName} />
        <FormProblem problem={form.problem} />
        <button className="main-button" disabled={form.busy}>
          Next
        </button>
      </form>
    </Cover>
  )
}
