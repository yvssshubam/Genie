import { useState } from 'react'
import { callServer } from '../api.js'
import { useForm } from '../cover/useForm.js'
import { goTo } from '../navigation.js'
import FoodRules, { Field } from '../pieces/FoodRules.jsx'
import { AskWindow } from '../pieces/SmallPieces.jsx'
import { placeOf, rulesOf, savedRules } from '../rules.js'
import { useFindMe } from '../useFindMe.js'
import { Problem, YouTabs } from './PlainPage.jsx'
import ThisChat from './ThisChat.jsx'

export default function FoodRulesPage({ choices, user, cart, loadUser, loadCart, onLogOut }) {
  return (
    <>
      <h1 className="plain-title">Your food rules</h1>
      <YouTabs current="Food rules" />
      <RulesForm choices={choices} user={user} loadUser={loadUser} loadCart={loadCart} />
      <ThisChat cart={cart} choices={choices} loadCart={loadCart} savedBudget={user.profile.budget} />
      <section className="plain-form plain-section">
        <h2>Claude and Cursor</h2>
        <p className="small">Order from your own AI app. You approve every order here.</p>
        <button className="second-button" onClick={() => goTo('/keys')}>
          Connect an app
        </button>
      </section>
      <section className="plain-form plain-section">
        <p className="small">
          {user.email ? `Logged in as ${user.email}` : 'This is the demo. After you log out, there is no way back to it.'}
        </p>
        <button className="second-button" onClick={onLogOut}>
          Log out
        </button>
      </section>
    </>
  )
}

function RulesForm({ choices, user, loadUser, loadCart }) {
  const [name, setName] = useState(user.name)
  const [rules, setRules] = useState(() => savedRules(user.profile, choices))
  const [isSaved, setIsSaved] = useState(false)
  const change = (part) => {
    setIsSaved(false)
    setRules((old) => ({ ...old, ...part }))
  }
  const findMe = useFindMe(change)

  const save = async (clearCart = false) => {
    await callServer('PUT', '/api/profile/food-rules', { name, ...rulesOf(rules, choices) })
    await loadUser() // "Budget for this chat" below changes with it
    if (await savePlace(rules, user.profile, clearCart)) await loadUser()
    await loadCart()
    setIsSaved(true)
  }
  const form = useForm(() => save())

  return (
    <form className="food-rules" onSubmit={form.onSubmit}>
      <Field label="Name" autoComplete="given-name" maxLength={50} required value={name} onChange={setName} />
      <FoodRules
        rules={rules}
        cities={choices.cities}
        onChange={(part) => change(findMe.forget(part))}
        onFindMe={findMe.start}
        placeNote={findMe.note || user.profile.delivery_note}
      />
      <PlaceProblem form={form} onClear={() => form.run(() => save(true))} />
      <button className="main-button" disabled={form.busy}>
        Save
      </button>
      <p className="small" role="status">
        {isSaved && 'Saved.'}
      </p>
    </form>
  )
}

// Only a changed place is sent: a new city measures the delivery time from its centre again.
async function savePlace(rules, profile, clearCart) {
  const isSame = rules.city === profile.city && rules.address === (profile.address_text ?? '')
  if (isSame && !rules.point) return false
  await callServer('PUT', '/api/profile/location', { ...placeOf(rules, 'keep'), clear_cart: clearCart })
  return true
}

// A new city would leave food from the old one in the cart, so the server asks first.
function PlaceProblem({ form, onClear }) {
  if (form.problem?.code !== 'CART_FROM_OTHER_CITY') return <Problem problem={form.problem} />
  return (
    <AskWindow
      title="Clear your cart?"
      text={form.problem.message}
      yes="Clear it and switch"
      no="Keep my cart"
      onYes={onClear}
      onNo={() => form.setProblem(null)}
    />
  )
}

// "Change" beside the address on the checkout page.
export function AddressPage({ user, loadUser }) {
  const { profile } = user
  const [address, setAddress] = useState(profile.address_text ?? '')
  const form = useForm(async () => {
    await callServer('PUT', '/api/profile/location', { city: profile.city, address_text: address, point: 'keep' })
    await loadUser()
    goTo('/cart')
  })
  return (
    <form className="plain-form" onSubmit={form.onSubmit}>
      <h1 className="plain-title">Your address</h1>
      <Field
        label={`Address in ${profile.city}`}
        autoComplete="street-address"
        required
        maxLength={300}
        value={address}
        onChange={setAddress}
      />
      <Problem problem={form.problem} />
      <button className="main-button" disabled={form.busy}>
        Save
      </button>
      <button type="button" className="second-button" onClick={() => goTo('/cart')}>
        Back to your order
      </button>
    </form>
  )
}
