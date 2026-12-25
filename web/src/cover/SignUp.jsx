import { useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import Cover from '../pieces/Cover.jsx'
import { Field } from '../pieces/FoodRules.jsx'
import FormProblem from './FormProblem.jsx'
import { useForm } from './useForm.js'

// The cover of the menu. The food rules come after it, on a second page.
export default function SignUp({ loadUser, onName, onDemo }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const form = useForm(async () => {
    await callServer('POST', '/api/signup', { email, password })
    onName(name)
    await loadUser()
    goTo('/setup')
  })

  return (
    <Cover
      title="Welcome to Twiggy"
      corner={{ label: 'Try the demo', onClick: () => form.run(onDemo) }}
      onBrowse={() => goTo('/restaurants')}
    >
      <form className="cover-form" onSubmit={form.onSubmit}>
        <Field label="Your name" autoComplete="given-name" maxLength={50} required value={name} onChange={setName} />
        <div className="two-fields is-one-on-phone">
          <Field label="Email" type="email" autoComplete="email" required value={email} onChange={setEmail} />
          <Field
            label="Password (8 letters or more)"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={setPassword}
          />
        </div>
        <FormProblem problem={form.problem} />
        <button className="main-button" disabled={form.busy}>
          Next
        </button>
        <p className="cover-login">
          Already have an account?
          <button type="button" className="link" onClick={() => goTo('/login')}>
            Log in
          </button>
        </p>
      </form>
    </Cover>
  )
}
