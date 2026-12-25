import { useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import Cover from '../pieces/Cover.jsx'
import { Field } from '../pieces/FoodRules.jsx'
import FormProblem from './FormProblem.jsx'
import { useForm } from './useForm.js'

export default function LogIn({ loadUser, openTheMenu, onDemo }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const askedPath = window.location.pathname
  const form = useForm(async () => {
    await callServer('POST', '/api/login', { email, password })
    // Another page asked for the login itself, such as an approval link. Stay on it.
    if (askedPath !== '/login') return loadUser()
    const { profile } = await callServer('GET', '/api/me')
    if (profile) return openTheMenu()
    await loadUser()
    goTo('/setup')
  })

  return (
    <Cover
      title="Welcome back"
      note={askedPath !== '/login' && 'Log in to see this page.'}
      corner={{ label: 'Try the demo', onClick: () => form.run(onDemo) }}
      onBrowse={() => goTo('/restaurants')}
    >
      <form className="cover-form" onSubmit={form.onSubmit}>
        <div className="two-fields is-one-on-phone">
          <Field label="Email" type="email" autoComplete="email" required value={email} onChange={setEmail} />
          <Field
            label="Password"
            type="password"
            autoComplete="current-password"
            required
            maxLength={128}
            value={password}
            onChange={setPassword}
          />
        </div>
        <FormProblem problem={form.problem} />
        <button className="main-button" disabled={form.busy}>
          {askedPath === '/login' ? 'Open the menu' : 'Log in'}
        </button>
        <p className="cover-login">
          New to Twiggy?
          <button type="button" className="link" onClick={() => goTo('/signup')}>
            Sign up
          </button>
        </p>
      </form>
    </Cover>
  )
}
