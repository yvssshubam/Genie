import { useState } from 'react'
import { callServer } from '../api.js'
import DeliveryPlace from '../DeliveryPlace.jsx'
import Link from '../Link.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'
import { placeToSend, usePlaceForm } from '../usePlaceForm.js'

export default function SignUp({ choices, loadUser }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const form = usePlaceForm({ city: '', address_text: '', point: 'default' }, async (place) => {
    await callServer('POST', '/api/signup', { email, password, ...placeToSend(place) })
    await loadUser()
    goTo('/food-rules')
  })

  return (
    <form onSubmit={form.onSubmit}>
      <h1>Sign up</h1>
      <label>
        Email
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      </label>
      <label>
        Password
        <input
          type="password"
          required
          maxLength={128}
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      <h2>Where should food be delivered?</h2>
      <DeliveryPlace
        cities={choices.cities}
        place={form.place}
        setPlace={form.setPlace}
        pointWithoutDevice="default"
      />
      <Problem problem={form.problem} onAnswerCity={form.answerCity} />
      <button disabled={form.busy}>Sign up</button>
      <p>
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </form>
  )
}
